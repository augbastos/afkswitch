"""Tests for cli/afkswitch.py. Run: python -I -m unittest discover -s test -p "test_*.py" -v"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "cli" / "afkswitch.py"
CASES = Path(__file__).resolve().parent / "statedir.cases.json"
ENV_KEYS = ("AFKSWITCH_STATE_DIR", "OS", "USERPROFILE", "HOME")

spec = importlib.util.spec_from_file_location("afkswitch_cli", CLI)
cli = importlib.util.module_from_spec(spec)
sys.modules["afkswitch_cli"] = cli
spec.loader.exec_module(cli)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "state"
        self.state = self.dir / "state.json"
        self.present = self.dir / "present"
        self.env = dict(os.environ, AFKSWITCH_STATE_DIR=str(self.dir), PYTHONIOENCODING="utf-8")

    def run_cli(self, *args, stdin=None):
        proc = subprocess.run([sys.executable, "-I", str(CLI), *args], env=self.env, input=stdin,
                              capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout.strip()

    def ok(self, *args):
        code, out = self.run_cli(*args)
        self.assertEqual(code, 0, out)
        return json.loads(out)

    def put(self, data):
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state.write_bytes(data if isinstance(data, bytes) else data.encode())

    def backups(self):
        return sorted(self.dir.glob("state.json.corrupt-*"))


class Transitions(Base):
    def test_afk_back_generation_and_present(self):
        a = self.ok("afk", "gone", "for", "lunch")
        self.assertEqual((a["changed"], a["generation"], a["context"], a["previous"], a["backup"]),
                         (True, 1, "gone for lunch", None, None))
        self.assertFalse(self.present.exists())
        b = self.ok("back")
        self.assertEqual((b["changed"], b["generation"], b["context"], b["status"]), (True, 2, None, "available"))
        self.assertEqual(b["previous"]["status"], "afk")
        self.assertIsInstance(b["afk_lasted"], str)
        self.assertTrue(self.present.exists())
        self.assertEqual(self.present.read_bytes(), b"")
        self.assertEqual(json.loads(self.state.read_text())["status"], "available")

    def test_a_new_note_keeps_when_the_absence_began(self):
        self.put(json.dumps({"version": 2, "status": "afk", "since": "2026-09-30T12:00:00+00:00", "context": "lunch",
                             "generation": 4}))
        out = self.ok("afk", "longer", "lunch")
        self.assertEqual((out["since"], out["generation"], out["context"]), ("2026-09-30T12:00:00+00:00", 5, "longer lunch"))

    def test_afk_alone_while_away_keeps_the_note(self):
        self.ok("afk", "lunch")
        out = self.ok("afk")
        self.assertEqual((out["changed"], out["context"], out["generation"]), (False, "lunch", 1))

    def test_status_with_any_note_can_be_piped(self):
        self.ok("afk", "--context", "\u65e5\u672c caf\u00e9 \U0001f600")
        env = {k: v for k, v in self.env.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        proc = subprocess.run([sys.executable, "-I", str(CLI), "status"], env=env, capture_output=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("\u65e5\u672c caf\u00e9 \U0001f600", proc.stdout.decode("utf-8"))

    def test_a_note_piped_with_windows_line_ends(self):
        proc = subprocess.run([sys.executable, "-I", str(CLI), "afk", "--context-stdin"], env=self.env,
                              input=b"lunch\r\nback at two\r\n", capture_output=True, timeout=60)
        self.assertEqual(json.loads(proc.stdout).get("context"), "lunch\nback at two", proc.stdout)

    def test_help_and_the_command_it_names(self):
        code, out = self.run_cli("--help")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("usage: afkswitch.py "), out)
        code, out = self.run_cli("status")
        self.assertIn("`afkswitch.py afk`", out)

    def test_idempotent_repeat(self):
        first = self.ok("afk", "x")
        again = self.ok("afk", "x")
        self.assertFalse(again["changed"])
        self.assertEqual((again["generation"], again["since"]), (first["generation"], first["since"]))
        self.ok("back")
        again = self.ok("back")
        self.assertFalse(again["changed"])
        self.assertEqual(again["generation"], 2)
        self.assertTrue(self.present.exists())

    def test_present_repaired_on_idempotent_repeat(self):
        self.ok("afk")
        self.dir.joinpath("present").write_bytes(b"")
        self.assertFalse(self.ok("afk")["changed"])
        self.assertFalse(self.present.exists())

    def test_new_note_bumps_generation(self):
        self.ok("afk", "one")
        r = self.ok("afk", "two")
        self.assertEqual((r["changed"], r["generation"]), (True, 2))

    def test_legacy_context_forms(self):
        self.assertEqual(self.ok("afk", "--context", "a b")["context"], "a b")
        self.assertEqual(self.ok("afk", "--context=c d")["context"], "c d")
        code, out = self.run_cli("afk", "--context-stdin", stdin="from stdin")
        self.assertEqual((code, json.loads(out)["context"]), (0, "from stdin"))

    def test_status(self):
        code, out = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertIn("no presence saved yet", out)
        self.ok("afk", "nap")
        code, out = self.run_cli("status")
        self.assertIn("AFK since", out)
        self.assertIn('"nap"', out)
        self.assertIn("g1", out)
        code, out = self.run_cli("status", "--json")
        self.assertEqual((code, json.loads(out)["status"], json.loads(out)["generation"]), (0, "afk", 1))

    def test_empty_file_no_backup(self):
        self.put("")
        self.assertEqual(self.ok("afk")["generation"], 1)
        self.assertEqual(self.backups(), [])

    def test_malformed_and_invalid_are_backed_up(self):
        for raw in (b"{not json", json.dumps({"version": 2, "status": "nope"}).encode(),
                    json.dumps({"version": 1, "status": "afk", "since": "2026-01-01T00:00:00Z",
                                "context": None}).encode()):
            for old in self.backups():
                old.unlink()
            self.put(raw)
            r = self.ok("afk", "n")
            self.assertEqual(r["generation"], 1)
            self.assertEqual(len(self.backups()), 1, raw)
            self.assertEqual(r["backup"], str(self.backups()[0]))
            self.assertEqual(self.backups()[0].read_bytes(), raw)
            self.assertEqual(json.loads(self.state.read_text())["version"], 2)

    def test_future_refused_untouched(self):
        raw = json.dumps({"version": 3, "x": 1}).encode()
        self.put(raw)
        code, out = self.run_cli("afk")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["error"], "unsupported_state_version")
        self.assertEqual(self.state.read_bytes(), raw)
        self.assertEqual(self.backups(), [])
        self.assertFalse(self.present.exists())
        self.assertEqual(self.run_cli("status")[0], 1)

    def test_stale_lock_is_broken(self):
        for offset in (-60, 60):
            self.dir.mkdir(parents=True, exist_ok=True)
            lock = self.dir / "state.json.lock"
            lock.write_text("dead")
            when = time.time() + offset
            os.utime(lock, (when, when))
            self.assertTrue(self.ok("afk", f"s{offset}")["changed"])
            self.assertFalse(lock.exists())

    def test_fresh_lock_that_replaced_a_dead_one_is_not_broken(self):
        self.dir.mkdir(parents=True)
        lock = self.dir / "state.json.lock"
        lock.write_bytes(b"dead")
        os.utime(lock, (time.time() - 60,) * 2)
        real_open = os.open

        def racing_open(path, flags, mode=0o777):
            # This writer judged the lock dead; before it takes the breaker, another breaks it and a third locks.
            if str(path).endswith(".lock.break") and lock.read_bytes() == b"dead":
                lock.unlink()
                lock.write_bytes(b"live")
            return real_open(path, flags, mode)

        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli, "LOCK_WAIT_SECONDS", 0.3), mock.patch.object(cli.os, "open", racing_open):
            with self.assertRaises(cli.CliError):
                cli.transition("afk")
        self.assertEqual(lock.read_bytes(), b"live")
        self.assertFalse((self.dir / "state.json.lock.break").exists())

    def test_breaker_left_by_a_crash_is_cleared(self):
        self.dir.mkdir(parents=True)
        for name in ("state.json.lock", "state.json.lock.break"):
            (self.dir / name).write_text("dead")
            os.utime(self.dir / name, (time.time() - 60,) * 2)
        self.assertTrue(self.ok("afk")["changed"])
        self.assertEqual(sorted(n.name for n in self.dir.iterdir() if ".lock" in n.name), [])

    def test_fresh_foreign_lock_fails_without_change(self):
        self.ok("afk", "keep")
        before = self.state.read_bytes()
        lock = self.dir / "state.json.lock"
        lock.write_text("someone else")
        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli, "LOCK_WAIT_SECONDS", 0.3):
            with self.assertRaises(cli.CliError) as cm:
                cli.transition("back")
        self.assertEqual(cm.exception.code, "state_transition_failed")
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(lock.read_text(), "someone else")

    def test_failed_replace_keeps_old_state(self):
        self.ok("back")
        before = self.state.read_bytes()
        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(cli.CliError) as cm:
                cli.transition("afk", "x")
        self.assertEqual(cm.exception.code, "state_transition_failed")
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(list(self.dir.glob("*.tmp")), [])
        self.assertTrue(self.present.exists())
        self.assertFalse((self.dir / "state.json.lock").exists())

    def test_orphans_swept_after_an_hour(self):
        self.ok("afk")
        old = self.dir / "state.json.1-abc.tmp"
        stale = self.dir / "state.json.lock.stale-abc"
        fresh = self.dir / "state.json.2-def.tmp"
        other = self.dir / "keep.tmp"
        for f in (old, stale, fresh, other):
            f.write_text("x")
        past = time.time() - 7200
        for f in (old, stale, other):
            os.utime(f, (past, past))
        self.ok("back")
        self.assertEqual((old.exists(), stale.exists(), fresh.exists(), other.exists()),
                         (False, False, True, True))

    @unittest.skipIf(os.name == "nt", "POSIX modes")
    def test_modes(self):
        self.ok("afk")
        self.assertEqual(self.dir.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        self.ok("back")
        self.assertEqual(self.present.stat().st_mode & 0o777, 0o600)

    @unittest.skipIf(os.name == "nt", "POSIX modes")
    def test_a_folder_the_user_named_keeps_its_mode(self):
        self.dir.mkdir(mode=0o755)
        os.chmod(self.dir, 0o755)
        self.ok("afk", "private note")
        self.assertEqual(self.dir.stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)

    def test_a_writer_that_lost_the_lock_saves_nothing(self):
        self.ok("back")
        before = self.state.read_bytes()
        lock = self.dir / "state.json.lock"
        real_load = cli.load

        def stalled(path):
            out = real_load(path)
            if lock.exists():  # it stalled past the stale age: another writer broke the lock and holds it now
                lock.write_bytes(b"newer holder")
            return out

        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli, "load", stalled):
            with self.assertRaises(cli.CliError) as cm:
                cli.transition("afk", "x")
        self.assertEqual(cm.exception.code, "state_transition_failed")
        self.assertIn("took over", cm.exception.message)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertTrue(self.present.exists())
        self.assertEqual(lock.read_bytes(), b"newer holder")  # not ours to remove

    def test_a_writer_that_loses_the_lock_after_present_went_does_not_put_it_back(self):
        self.ok("back")
        before = self.state.read_bytes()
        lock = self.dir / "state.json.lock"
        real = cli.set_present

        def then_stolen(directory, here):
            real(directory, here)
            lock.write_bytes(b"newer holder")

        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli, "set_present", then_stolen):
            with self.assertRaises(cli.CliError) as cm:
                cli.transition("afk")
        self.assertIn("took over", cm.exception.message)
        self.assertEqual(self.state.read_bytes(), before)
        self.assertFalse(self.present.exists())  # removed while it held the lock; the new holder sets it
        self.assertEqual(lock.read_bytes(), b"newer holder")

    def test_a_writer_that_loses_the_lock_after_saving_leaves_present_with_a_warning(self):
        self.ok("afk")
        lock = self.dir / "state.json.lock"
        real = os.replace

        def then_stolen(src, dst):
            real(src, dst)
            if str(dst).endswith("state.json"):
                lock.write_bytes(b"newer holder")

        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli.os, "replace", then_stolen):
            r = cli.transition("back")
        self.assertEqual((r["ok"], r["status"]), (True, "available"))
        self.assertIn("holds the lock", r["warning"])
        self.assertFalse(self.present.exists())
        self.assertEqual(lock.read_bytes(), b"newer holder")

    def test_a_state_another_writer_replaced_before_the_read_back_is_a_failure(self):
        self.ok("back")
        real_load, calls = cli.load, []
        theirs = {"version": 2, "status": "available", "since": cli.now_iso(), "context": None, "generation": 9}

        def replaced_after(path):
            calls.append(path)
            if len(calls) == 2:  # the first read is the prior state; the next one is the read-back
                path.write_text(json.dumps(theirs))
            return real_load(path)

        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli, "load", replaced_after):
            with self.assertRaises(cli.CliError) as cm:
                cli.transition("afk", "note")
        self.assertIn("did not read back", cm.exception.message)
        self.assertEqual(json.loads(self.state.read_text()), theirs)
        self.assertTrue(self.present.exists())

    def test_a_failure_after_saving_is_a_warning_not_a_failure(self):
        self.ok("afk")
        real = cli.set_present

        def no_space(directory, here):
            if here:
                raise OSError(28, "No space left on device")
            return real(directory, here)

        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli, "set_present", no_space):
            r = cli.transition("back")
        self.assertEqual((r["ok"], r["status"]), (True, "available"))
        self.assertIn("present file could not be updated", r["warning"])
        self.assertEqual(json.loads(self.state.read_text())["status"], "available")
        self.assertIsNone(self.ok("afk")["warning"])

    def test_a_read_back_that_fails_after_the_replace_is_a_warning(self):
        self.ok("back")
        real_load, calls = cli.load, []

        def busy_after_replace(path):
            calls.append(path)
            if len(calls) > 1:  # the first read is the prior state; the next one is the read-back
                raise PermissionError(13, "busy")
            return real_load(path)

        with mock.patch.dict(os.environ, {"AFKSWITCH_STATE_DIR": str(self.dir)}), \
                mock.patch.object(cli, "load", busy_after_replace):
            r = cli.transition("afk", "x")
        self.assertIn("could not be read back", r["warning"])
        self.assertEqual(json.loads(self.state.read_text())["status"], "afk")
        self.assertFalse(self.present.exists())


class Usage(Base):
    def test_usage_errors_exit_2(self):
        for args in ((), ("nope",), ("status", "extra"), ("afk", "--bogus"), ("afk", "--context"),
                     ("status", "--json", "x")):
            code, out = self.run_cli(*args)
            self.assertEqual(code, 2, args)
            self.assertEqual(json.loads(out)["error"], "usage")
        self.assertFalse(self.dir.exists())

    def test_bad_notes_refused(self):
        code, out = self.run_cli("afk", "bad\x07note")
        self.assertEqual((code, json.loads(out)["error"]), (1, "invalid_context"))
        code, out = self.run_cli("afk", "x" * 2049)
        self.assertEqual((code, json.loads(out)["error"]), (1, "context_too_long"))
        self.assertEqual(self.run_cli("afk", "x" * 2048)[0], 0)

    def test_output_is_one_ascii_line(self):
        code, out = self.run_cli("afk", "café")
        self.assertEqual(len(out.splitlines()), 1)
        out.encode("ascii")
        self.assertEqual(json.loads(out)["context"], "café")


class StateDir(unittest.TestCase):
    def test_fixture(self):
        cases = json.loads(CASES.read_text())
        self.assertGreater(len(cases), 0)
        for case in cases:
            env = {k: v for k, v in os.environ.items() if k not in ENV_KEYS}
            env.update(case["env"])
            with mock.patch.dict(os.environ, env, clear=True):
                if case["expect"] == "":  # refused: relative, or a drive or file system root
                    with self.assertRaises(cli.CliError, msg=case):
                        cli.state_dir()
                else:
                    self.assertEqual(str(cli.state_dir()).replace("\\", "/"), case["expect"], case)

    def test_a_refused_override_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, AFKSWITCH_STATE_DIR="relative-state", PYTHONIOENCODING="utf-8")
            proc = subprocess.run([sys.executable, "-I", str(CLI), "afk"], env=env, cwd=tmp,
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual((proc.returncode, json.loads(proc.stdout)["error"]), (1, "invalid_state_dir"))
            self.assertEqual(os.listdir(tmp), [])


class SharedCases(unittest.TestCase):
    def test_same_verdict_as_the_mod(self):
        cases = json.loads((ROOT / "test" / "state.cases.json").read_text(encoding="utf-8"))
        self.assertGreater(len(cases), 40)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            for case in cases:
                path.write_bytes(bytes.fromhex(case["hex"]) if "hex" in case else case["raw"].encode("utf-8"))
                self.assertEqual(cli.load(path).kind, case["kind"], case)

    def test_a_time_the_local_clock_cannot_show_is_printed_as_saved(self):
        state = {"status": "afk", "since": "0001-01-01T00:00:00+23:59", "context": None, "generation": 1}
        self.assertIn("0001-01-01T00:00:00+23:59", cli.describe(state))

    def test_deep_nesting_is_malformed_not_a_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text("[" * 200000)
            self.assertEqual(cli.load(path).kind, "malformed")


if __name__ == "__main__":
    unittest.main()
