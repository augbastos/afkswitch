#!/usr/bin/env python3
"""AFKSwitch CLI: the optional, deterministic way to change presence from a terminal or an agent.

    afkswitch.py afk [NOTE WORDS... | --context TEXT | --context=TEXT | --context-stdin]
    afkswitch.py back
    afkswitch.py status [--json]

`afk` and `back` print one ASCII JSON line and exit 0 (ok), 1 (failed) or 2 (usage).
Standard library only, Python 3.9+. It follows the same on-disk protocol as the mod
(plugin/hooks/presence.ts): a lock file, a temp file replaced over state.json, and an empty
`present` file that exists exactly while the state says available. AFKSWITCH_STATE_DIR
overrides the state directory.
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

STATE_VERSION = 2
MAX_CONTEXT = 2048  # Unicode code points
STATUSES = ("available", "afk")
LOCK_STALE_SECONDS = 10.0  # a transition holds the lock for milliseconds; older means a crash
LOCK_WAIT_SECONDS = 15.0   # longer than the stale age, so a crashed holder never blocks us
ORPHAN_SECONDS = 3600.0
IS_WINDOWS = os.name == "nt"
BINARY = getattr(os, "O_BINARY", 0)
USAGE = "usage: afkswitch.py afk [NOTE... | --context TEXT | --context-stdin] | back | status [--json]"

_SINCE = re.compile(r"\d{4}-\d{2}-\d{2}T(\d{2}):(\d{2}):(\d{2})(\.\d+)?(Z|[+-](\d{2}):(\d{2}))", re.ASCII)
_ABSOLUTE = re.compile(r"^([A-Za-z]:[\\/]|\\\\|/)")


class CliError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------- paths and time

def state_dir() -> Path:
    """Same rule as stateDir() in presence.ts; test/statedir.cases.json pins both. An override that is
    relative, or names a drive or file system root, is refused."""
    env = os.environ
    trim = "\\/"
    if env.get("AFKSWITCH_STATE_DIR"):
        value = env["AFKSWITCH_STATE_DIR"]
        folder = value.rstrip(trim)
        if not _ABSOLUTE.match(value) or not folder or re.fullmatch(r"[A-Za-z]:", folder):
            raise CliError("invalid_state_dir", "AFKSWITCH_STATE_DIR must be an absolute path to a folder")
        return Path(folder)
    profile = env.get("USERPROFILE") if env.get("OS") == "Windows_NT" else None
    home = profile if profile and _ABSOLUTE.match(profile) else env.get("HOME")
    if home and _ABSOLUTE.match(home):
        return Path(home.rstrip(trim) + "/.afkswitch")
    return Path.home() / ".afkswitch"


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def parse_since(value) -> datetime | None:
    """ISO 8601 date-time with seconds and an explicit offset; None when invalid."""
    match = _SINCE.fullmatch(value) if isinstance(value, str) else None
    # The clock fields are checked here, not left to fromisoformat: newer Pythons accept hour 24 and
    # offset minute 60, which the mod and older Pythons refuse. The calendar is fromisoformat's.
    if not match or int(match[1]) > 23 or int(match[2]) > 59 or int(match[3]) > 59 \
            or int(match[6] or 0) > 23 or int(match[7] or 0) > 59:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    if "." in text:  # fromisoformat before 3.11 accepts only 3 or 6 fraction digits
        head, rest = text.split(".", 1)
        digits, offset = rest[:-6], rest[-6:]
        text = f"{head}.{(digits + '000000')[:6]}{offset}"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def format_duration(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds}s"
    minutes, secs = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {secs}s" if secs else f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {minutes}m"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h"


# ---------------------------------------------------------------- validation

def context_problem(context) -> str | None:
    if context is None:
        return None
    if not isinstance(context, str):
        return "context must be text or null"
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in context):
        return "context must contain Unicode scalar values; lone surrogates are forbidden"
    for ch in context:
        point = ord(ch)
        if (point < 0x20 and ch not in "\n\t") or 0x7F <= point <= 0x9F:
            return f"context contains forbidden control U+{point:04X}; nothing was saved"
    if len(context) > MAX_CONTEXT:
        return f"context is {len(context)} characters; the limit is {MAX_CONTEXT}. Nothing was saved"
    return None


def _number(text: str):
    # JavaScript reads 3.0 and 1e2 as the integers 3 and 100: so does this, so the mod and the CLI agree on a file.
    value = float(text)
    return int(value) if value.is_integer() else value


def _no_constant(text: str):
    raise ValueError(f"{text} is not JSON")


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def problems_v2(obj) -> list:
    if not isinstance(obj, dict):
        return ["state is not a JSON object"]
    found = []
    if set(obj) != {"version", "status", "since", "context", "generation"}:
        found.append("keys must be exactly version, status, since, context, generation")
    if obj.get("version") != STATE_VERSION or not _is_int(obj.get("version")):
        found.append("version must be 2")
    if obj.get("status") not in STATUSES:
        found.append("status must be available or afk")
    if parse_since(obj.get("since")) is None:
        found.append("since must be ISO 8601 with an offset")
    problem = context_problem(obj.get("context"))
    if problem:
        found.append(problem)
    if obj.get("status") == "available" and obj.get("context") is not None:
        found.append("an available state has no context")
    generation = obj.get("generation")
    if not _is_int(generation) or generation < 1:
        found.append("generation must be an integer >= 1")
    return found


# ---------------------------------------------------------------- reading

class Prior:
    """What was on disk. kind: missing, empty, malformed, invalid, future or ok."""

    def __init__(self, kind: str, state: dict | None = None, version=None):
        self.kind = kind
        self.state = state  # a valid v2 dict, only when kind is ok
        self.version = version


def _read_bytes(path: Path) -> bytes | None:
    for attempt in range(20):
        try:
            with open(path, "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None
        except PermissionError:
            # Windows refuses to open a file for the instant another process replaces it.
            if not IS_WINDOWS or attempt == 19:
                raise
            time.sleep(0.02)
    return None


# What JavaScript's String.prototype.trim() removes, so an "empty" file is the same file for the mod and the CLI.
_JS_SPACE = "\t\n\v\f\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"


def load(path: Path) -> Prior:
    raw = _read_bytes(path)
    if raw is None:
        return Prior("missing")
    # Bytes that are not UTF-8 read as U+FFFD, as the mod reads them.
    text = raw.decode("utf-8-sig", errors="replace")
    if not text.strip(_JS_SPACE):
        return Prior("empty")
    try:
        obj = json.loads(text, parse_float=_number, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        return Prior("malformed")
    version = obj.get("version") if isinstance(obj, dict) else None
    if _is_int(version) and version > STATE_VERSION:
        return Prior("future", version=version)
    if problems_v2(obj):  # a v1 file lands here too: it is simply invalid
        return Prior("invalid")
    return Prior("ok", state=obj, version=STATE_VERSION)


# ---------------------------------------------------------------- writing

def ensure_dir(directory: Path) -> None:
    made = not directory.exists()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Narrowed to the owner on every change, as the mod does: the default folder, or one made here.
    # A folder the user named in AFKSWITCH_STATE_DIR keeps the mode they gave it.
    if not IS_WINDOWS and (made or not os.environ.get("AFKSWITCH_STATE_DIR")):
        try:
            os.chmod(directory, 0o700)
        except OSError:
            pass


def _retry_windows(action, attempts: int, pause: float) -> None:
    """Run action(); on Windows, retry a PermissionError (another process holds the file open)."""
    for attempt in range(attempts):
        try:
            action()
            return
        except PermissionError:
            if not IS_WINDOWS or attempt == attempts - 1:
                raise
            time.sleep(pause)


@contextmanager
def locked(directory: Path):
    """Hold state.json.lock (created with O_EXCL) for the whole transition."""
    path = directory / "state.json.lock"
    token = f"{os.getpid()} {uuid.uuid4().hex}".encode("ascii")
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    refused_since = None
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | BINARY, 0o600)
        except FileExistsError:
            refused_since = None
            try:
                if _stale(path):
                    _break_dead(path, token)
            except OSError:
                pass
        except PermissionError:
            # Windows reports a lock file that is being deleted as "access denied".
            if not IS_WINDOWS:
                raise
            refused_since = refused_since or time.monotonic()
            if time.monotonic() - refused_since > 1.0:
                raise
        else:
            try:
                os.write(fd, token)
            finally:
                os.close(fd)
            break
        if time.monotonic() > deadline:
            raise CliError("state_transition_failed",
                           "state transition failed: state is busy (lock held by another change)")
        time.sleep(0.002 + random.random() * 0.01)
    try:
        yield lambda: _holds(path, token)
    finally:
        _release(path, token)


def _holds(path: Path, token: bytes) -> bool:
    """Whether this writer still holds the lock: one that stalled past the stale age may have lost it."""
    try:
        return _read_bytes(path) == token
    except OSError:
        return False


def _stale(file: Path) -> bool:
    # in either direction: a clock set back must not make a dead lock immortal
    return abs(time.time() - os.stat(file).st_mtime) > LOCK_STALE_SECONDS


def _break_dead(path: Path, token: bytes) -> None:
    """Same rule as breakDead() in presence.ts: only the holder of state.json.lock.break removes a dead
    lock, after looking again, so a fresh lock that took a dead one's place is never mistaken for it."""
    breaker = path.with_name(path.name + ".break")
    try:
        fd = os.open(breaker, os.O_CREAT | os.O_EXCL | os.O_WRONLY | BINARY, 0o600)
    except FileExistsError:
        # shortcut: a breaker that crashed in its few milliseconds is cleared once stale, and two writers
        # clearing the same one could both break; upgrade if two crashes in a row ever race in practice.
        if _stale(breaker):
            os.unlink(breaker)
        return
    try:
        os.write(fd, token)
    except OSError:
        os.close(fd)
        breaker.unlink(missing_ok=True)  # ours and empty: left there it would stop every breaker for 10 s
        raise
    os.close(fd)
    try:
        dead = _read_bytes(path)
        if _stale(path) and _read_bytes(path) == dead:
            os.unlink(path)
    finally:
        _release(breaker, token)


def _release(path: Path, token: bytes) -> None:
    def release():
        try:  # only the holder releases: a file broken as stale and retaken is not ours
            if path.read_bytes() == token:
                os.unlink(path)
        except FileNotFoundError:
            pass
    _retry_windows(release, 50, 0.01)


TAKEN_OVER = "another change took over while this one was stalled; nothing was saved"
LEFT_TO_HOLDER = "saved, but another change now holds the lock; the present file was left to it"


def write_atomic(path: Path, state: dict, mine) -> None:
    """Replaces state.json through a temporary file. Raises only when the replace did not happen."""
    data = (json.dumps(state, ensure_ascii=False) + "\n").encode("utf-8")
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{uuid.uuid4().hex[:8]}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | BINARY, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if not mine():
            raise OSError(TAKEN_OVER)
        _retry_windows(lambda: os.replace(tmp, path), 50, 0.02)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_backup(path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for n in range(1000):
        candidate = path.with_name(f"{path.name}.corrupt-{stamp}" + (f"-{n}" if n else ""))
        try:  # created private from the first byte: the note may be in it
            fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL | BINARY, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "wb") as f:
            f.write(path.read_bytes())
        return candidate
    raise OSError("could not choose a backup file name")


def set_present(directory: Path, here: bool) -> None:
    path = directory / "present"
    if here:
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | BINARY, 0o600))
    else:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def sweep(directory: Path) -> None:
    try:
        for entry in os.scandir(directory):
            name = entry.name
            if name.startswith("state.json.") and (name.endswith(".tmp") or ".lock.stale-" in name):
                try:
                    if time.time() - entry.stat().st_mtime > ORPHAN_SECONDS:
                        os.unlink(entry.path)
                except OSError:
                    pass
    except OSError:
        pass


# ---------------------------------------------------------------- commands

def public(state: dict | None) -> dict | None:
    return None if state is None else {k: state[k] for k in ("status", "generation", "since", "context")}


def afk_lasted(previous: dict | None) -> str | None:
    if not previous or previous["status"] != "afk":
        return None
    started = parse_since(previous["since"])
    seconds = int((datetime.now(timezone.utc) - started).total_seconds()) if started else -1
    return format_duration(seconds) if seconds >= 0 else None  # a clock moved back: say nothing


def transition(command: str, context: str | None = None) -> dict:
    status = "afk" if command == "afk" else "available"
    context = context if status == "afk" and context else None
    problem = context_problem(context)
    if problem:
        raise CliError("context_too_long" if len(context) > MAX_CONTEXT else "invalid_context", problem)
    directory = state_dir()
    path = directory / "state.json"
    backup = warning = None
    try:
        ensure_dir(directory)
        with locked(directory) as mine:
            prior = load(path)
            if prior.kind == "future":
                raise CliError("unsupported_state_version", f"unsupported state version {prior.version}")
            previous = prior.state
            same = (previous is not None and previous["status"] == status
                    # `afk` alone keeps the note
                    and (previous["context"] == context or (status == "afk" and context is None)))
            new = previous if same else {
                "version": STATE_VERSION, "status": status, "context": context,
                # A new note while away is a change, not a new absence: `since` stays.
                "since": previous["since"] if previous and previous["status"] == status else now_iso(),
                "generation": (previous["generation"] if previous else 0) + 1}
            if not same:
                if prior.kind in ("malformed", "invalid"):
                    backup = write_backup(path)
                if status == "afk":  # first, so `present` never claims the user is here while away
                    if not mine():
                        raise OSError(TAKEN_OVER)
                    set_present(directory, False)
                try:
                    write_atomic(path, new, mine)
                except BaseException:
                    # Not replaced: `present` follows what is on disk now, unless a newer holder already made it so
                    try:
                        after = load(path)
                        if after.kind == "ok" and mine():
                            set_present(directory, after.state["status"] == "available")
                    except OSError:
                        pass
                    raise
                # Replaced: saved. A read-back that fails now is a warning; a different state means another writer won.
                try:
                    check = load(path)
                except OSError:
                    check = None
                if check is not None and check.kind == "ok" and check.state != new:
                    if mine():
                        set_present(directory, check.state["status"] == "available")
                    raise OSError("the saved state did not read back as written")
                if check is None or check.kind != "ok":
                    warning = "saved, but it could not be read back to check it"
            try:
                if mine():  # a writer that lost the lock after saving leaves `present` to the one that took over
                    set_present(directory, new["status"] == "available")
                elif warning is None:
                    warning = LEFT_TO_HOLDER
            except OSError as exc:
                warning = f"saved, but the present file could not be updated: {exc.strerror or exc}"
            sweep(directory)
    except CliError:
        raise
    except OSError as exc:
        raise CliError("state_transition_failed", f"state transition failed: {exc.strerror or exc}")
    return {
        "ok": True, "command": command, "changed": not same, "status": new["status"],
        "generation": new["generation"], "since": new["since"], "context": new["context"],
        "previous": public(previous), "afk_lasted": afk_lasted(previous) if command == "back" else None,
        "backup": str(backup) if backup else None, "warning": warning,
    }


def read_status() -> dict:
    try:
        prior = load(state_dir() / "state.json")
    except OSError as exc:
        raise CliError("state_read_failed", f"state read failed: {exc.strerror or exc}")
    if prior.kind == "future":
        raise CliError("unsupported_state_version", f"unsupported state version {prior.version}")
    return prior.state or {"status": None, "found": prior.kind}


def describe(state: dict) -> str:
    """One line: `AFK since 14:02 (2h 5m) · "sleep" · g31`."""
    if state["status"] is None:
        if state["found"] == "missing":
            return "no presence saved yet · run `afkswitch.py afk` when you leave"
        return f"state.json is {state['found']} · run `afkswitch.py afk` or `afkswitch.py back` to replace it"
    since = parse_since(state["since"])
    try:
        when = since.astimezone().strftime("%H:%M") if since else state["since"]
    except (OverflowError, ValueError, OSError):  # valid, but beyond what the local clock can show
        when = state["since"]
    first = f"{'AFK' if state['status'] == 'afk' else 'here'} since {when}"
    if since:
        first += f" ({format_duration(max(int((datetime.now(timezone.utc) - since).total_seconds()), 0))})"
    parts = [first]
    if state["context"]:
        parts.append(json.dumps(state["context"], ensure_ascii=False))
    parts.append(f"g{state['generation']}")
    return " · ".join(parts)


def parse_note(rest: list) -> str | None:
    if not rest:
        return None
    first = rest[0]
    if first == "--context" and len(rest) == 2:
        return rest[1]
    if first.startswith("--context=") and len(rest) == 1:
        return first[len("--context="):]
    if rest == ["--context-stdin"]:
        data = sys.stdin.buffer.read()
        try:
            # As a shell pipes it: Windows line ends, and a last one that is not part of the note.
            return data.decode("utf-8-sig").replace("\r\n", "\n").removesuffix("\n")
        except UnicodeDecodeError:
            raise CliError("invalid_context", "context is not valid UTF-8 text")
    if first.startswith("--"):
        raise CliError("usage", USAGE)
    return " ".join(rest)


def run(argv: list) -> str:
    if not argv or argv[0] not in ("afk", "back", "status"):
        raise CliError("usage", USAGE)
    command, rest = argv[0], argv[1:]
    if command == "status":
        if rest not in ([], ["--json"]):
            raise CliError("usage", USAGE)
        state = read_status()
        return json.dumps(state, ensure_ascii=True) if rest else describe(state)
    return json.dumps(transition(command, parse_note(rest)), ensure_ascii=True)


def main(argv: list | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args in (["--help"], ["-h"]):
        print(USAGE)
        return 0
    try:
        out, code = run(args), 0
    except CliError as exc:
        out = json.dumps({"ok": False, "error": exc.code, "message": exc.message}, ensure_ascii=True)
        code = 2 if exc.code == "usage" else 1
    sys.stdout.write(out + "\n")
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    # A pipe on Windows takes the system code page, which cannot hold every note.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
