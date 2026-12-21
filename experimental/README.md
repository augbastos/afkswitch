# Experimental: other agents

This folder holds the AFKSwitch adapters for Codex, Hermes Agent, Cursor, GitHub Copilot
CLI and Antigravity CLI, and a generic helper for local agents. They are frozen. They
moved here from 0.9 with three changes: the installer refuses to install for Claude Code,
uninstalling one host keeps the shared command, and the state helper keeps the `present`
file. Unlike the mod and the CLI, the helper still migrates a version-1 state file. They
get no new features. They are tested with synthetic input only and have not been run
against current versions of those agents.

Claude Code does not use this folder. Install the plugin instead:
`claude plugin install afkswitch@afkswitch`.

From a clone of this repository (Python 3.9 or newer):

```text
python experimental/scripts/install.py --dry-run               # show what would change
python experimental/scripts/install.py                         # review the diff, then confirm
python experimental/scripts/install.py --host codex,cursor     # only some agents
python experimental/scripts/install.py --uninstall             # remove what it added
```

The installer shows every change first and backs up each file it edits. It copies the
adapters to a folder of its own, and adds an `afkswitch` command. A run with
`--host claude` is refused, except with `--uninstall`, which removes only the hooks and
skills an older version put into Claude Code and keeps the shared command. Only
`--uninstall` with no host removes the command and the installer's folder.

These writers share the [presence protocol](../spec/presence.md): the same
`~/.afkswitch/state.json` and the same lock as the plugin and the CLI. Their tests are in
[`conformance/`](conformance/README.md).
