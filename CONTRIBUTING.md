# Contributing to AFKSwitch

AFKSwitch should stay small.

## Design rule

Reuse what Claude Code already does before building anything. The mod uses the host's own
file watcher, session list, transcript rows and SendMessage. It adds no daemon, server,
database or message broker.

## Product boundary

AFKSwitch owns:

- `/afk`, `/back` and the switch;
- the on-disk presence protocol in [`spec/presence.md`](spec/presence.md);
- the one-file CLI in `cli/afkswitch.py`.

It does not own fleet discovery, broadcasting, scheduling, orchestration, remote control,
authentication or permission management. Presence is not permission: do not add a path
where being away approves something.

## Layout

| Path | What is in it |
|---|---|
| `plugin/` | The Claude Code mod: `hooks/presence.ts` (state and rules), `hooks/switch.tsx` (commands, switch, hooks), `hooks/decorations.ts` |
| `cli/` | The standard-library CLI |
| `spec/` | The presence protocol and the state schema |
| `test/` | Tests for the state files and the CLI, and repository checks |
| `experimental/` | Frozen adapters for other agents, with their own tests |
| `docs/` | Details and the coverage record |

## Tests

Run these from the repository root. Python 3.9 or newer and Node 22.6 or newer.

```text
node --experimental-strip-types --no-warnings --test test/state.fs.test.ts
python -m unittest discover -s test -p "test_*.py"
claude plugin test plugin
```

Run `claude plugin test` from outside the checkout and pass the path: Claude Code will not run
`plugin test` inside a folder it has not trusted. For example, from your home folder:
`claude plugin test <path to the clone>/plugin`.

The first command runs the mod's state code against real files. The second tests the CLI
and the repository: no personal paths in tracked files, the CI contract, and versions that
agree. The third runs the mod against a simulated Claude Code host. CI repeats them, and
also runs `claude plugin validate --strict` on the plugin and on the marketplace manifest.

For the frozen adapters, see [`experimental/conformance/README.md`](experimental/conformance/README.md).

## Pull requests

Keep changes focused. Update the README and the docs when behavior changes: they state
what the code does. Do not claim a host works without a test or a dated live check, and
record a live check in [`docs/compatibility.md`](docs/compatibility.md) with the host
version, the date and the operating system. Do not put local paths, personal data or
machine descriptions in tracked files.
