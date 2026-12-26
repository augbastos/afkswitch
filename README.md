# AFKSwitch

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/hero-dark.png">
  <img src="assets/readme/hero-light.png" alt="AFKSwitch — away and back presence for your agents">
</picture>

[![CI](https://github.com/augbastos/afkswitch/actions/workflows/ci.yml/badge.svg)](https://github.com/augbastos/afkswitch/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/augbastos/afkswitch)](https://github.com/augbastos/afkswitch/releases)

**AFKSwitch by augbastos** — Tell your agents when you're away and when you're back.

AFKSwitch is a Claude Code plugin. In the Claude Code CLI, click the switch above the
prompt, or type `/afk`, when you leave. Click again, or type `/back`, when you return. Clicks need
Claude Code's fullscreen interface (`/tui fullscreen`); `/afk` and `/back` work in any. Presence is not
permission: being away changes no approval rule unless you turn that option on.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/states-dark.png">
  <img src="assets/readme/states-light.png" alt="The switch in its two states: at the computer (set by /back) and away from the computer (set by /afk)">
</picture>

## Install

Needs Claude Code 2.1.333 or later. The plugin is a native Claude Code mod in TypeScript.
It needs no Python, starts no hook process and installs no skills. One mod for Windows, macOS and Linux.
Tested on Windows; reports from macOS and Linux are welcome: type `/afk-report`. What was tested is on
the [compatibility page](docs/compatibility.md).

```text
/plugin marketplace add augbastos/afkswitch
/plugin install afkswitch@afkswitch
/reload-plugins
```

Set the two [options](#approvals-while-away) in `/config` or at install. To remove it:
`claude plugin uninstall afkswitch@afkswitch`. If you added `CLAUDE_CLIENT_PRESENCE_FILE`
to your settings, remove it from the `env` block too. Otherwise Claude Code keeps reading
a `present` file that no longer changes.

## Use

```text
/afk [note]                              I'm away. The note is optional.
/back                                    I'm back. Shows what needs me.
/back ask [n | all | names] [--yes]      Also ask other sessions for a short report.
/afk-report                              Report a problem: a GitHub link with your versions filled in.
```

The switch does the same as `/afk` and `/back` without a note. Orange border: away. In a
terminal too short for the box it takes one row without the border, and the cells `■□`
(away) and `□■` (available) still show the state.

`/back` shows a local summary and starts no model turn. It runs `claude agents --json --all`
once and groups your other sessions (Needs you, Busy, Turn ended and so on). "Turn ended"
does not mean finished: a question asked in plain text lands there. On screen the summary
is shown to you only and is not added to the session's context.

`/back ask` is the explicit, paid option. It opens one turn in this session that asks the
model to send one fixed question with Claude Code's SendMessage tool. The targets are up
to 5 sessions: first those that need you, then busy ones, then ones that moved while you
were away. Or name them, or use `all`. More than 5 needs `--yes`. The cost is printed.
Claude Code's own rules for messages between sessions apply. It needs an interactive
session: in one with no person at it (`claude -p`) it is refused before anything changes.

If you already have your own `/afk` or `/back` skill or command, yours answers.

## What agents are told

When you go away, each conversation gets one short note at its next step. Subagents and
workflow agents get it in their own conversation. For example:

```text
AFKSwitch (a plugin the user installed): the user is away since 2026-12-13 14:02 (UTC+00:00). Their note: "lunch". Being away changes no permission.
```

A note over 2048 characters is refused. The notice shows the first 300. When you come
back, only conversations that were told you were away get `AFKSwitch: the user is back.`
A session that never met an absence gets nothing. After a compaction the note is given
again.

`/afk` and `/back` send nothing to other sessions (only `/back ask` does). Open sessions
show a change on their switch through Claude Code's file watcher, and the agent in each is
told at its next step: a prompt, the start of a turn or the end of a batch of tool calls. An
idle session is left alone, however often you switch.

## Approvals while away

By default, approval requests behave as Claude Code does on its own.

Option `declineWhileAway` (off by default): while you are away, a request that
would wait for you is declined at once, so the agent moves on. That includes a request you
would otherwise have approved from Remote Control. It never approves anything. It
leaves alone AskUserQuestion and plan-mode prompts, sessions with no person at them (`-p`,
SDK) and any request another hook already decided. After 20 declines in a row with no tool
that ran in between, it stops and the native prompt waits. The count starts again when your
presence changes. When you return, the summary lists what was declined, by session and tool:
`Requests declined (3): web (Bash 2, Edit 1)`.

Where an organization's policy keeps user mods from running `classic.*` hooks, this option
does nothing (not checked live). Claude Code's own `permissions.denyInsteadOfPrompting`
setting always declines. Option `decorations` (off): a playful label beside the switch.

## Optional presence file

`~/.afkswitch/present` exists while `state.json` says available: `/back` (or the
switch) creates it and `/afk` removes it. With no state file yet there is no `present`
either, so run `/back` once before you set `CLAUDE_CLIENT_PRESENCE_FILE`. It has an effect
only if you point Claude Code at it, with this in the `env` block of your settings. Its
end-to-end effect is not verified; see the [compatibility page](docs/compatibility.md).

```json
{ "env": { "CLAUDE_CLIENT_PRESENCE_FILE": "<home>/.afkswitch/present" } }
```

## Scripting

1. `python cli/afkswitch.py status [--json] | afk [note] | back`: one standard-library
   file, outside the plugin. It never runs a model.
2. `claude -p --tools "" --model haiku "/afk note"`: needs a signed-in Claude Code.
   Success is exit code 0 and an output that starts with `afkswitch:`. In Git Bash, put
   `MSYS_NO_PATHCONV=1` in front, or `/afk` becomes a file path. If the mod did not load in that
   run, the text goes to the model instead: a small paid turn, nothing saved (seen on
   Claude Code 2.1.346 on Windows). Use the CLI above when a run must never reach a model.

## Upgrading

From 0.9 or earlier:

```text
claude plugin marketplace update afkswitch
claude plugin update afkswitch@afkswitch
```

Then restart, or run `/reload-plugins`, in every open session: a session opened before
the update keeps the old code.

Old AFKSwitch versions installed skills named `afk` and `back`. If one is still there, it
answers `/afk` and `/back` before the mod does, and the switch warns about it. Look in
`~/.claude/skills/afk` and `~/.claude/skills/back` (and `.claude/skills/` in a project).
Remove a folder only if its `SKILL.md` is AFKSwitch's. Or run the old installer's
`--uninstall`, below. From a clone of this repository:

- Old `install.py` or `install.ps1` hooks for Claude Code keep declining approvals while
  you are away, and the switch shows a warning. Remove them with
  `python experimental/scripts/install.py --uninstall --host claude`. That removes only
  the Claude Code part. `--uninstall` alone removes everything the installer put in
  place, except a PATH entry added with `--add-to-path`. A skill folder you edited since is
  moved, not deleted, to `afkswitch-backup-<UTC time>/` next to the skills folder. If a
  host could not be undone, the shared app folder and the `afkswitch` command stay and the
  installer says so: run it again after fixing that host.
- If you also installed for other agents, run `python experimental/scripts/install.py`
  once, so their helper keeps the `present` file too.
- If you installed AFKSwitch as a Codex plugin from this marketplace, remove that plugin
  and use `python experimental/scripts/install.py --host codex`.

To go back to 0.9, use a clone at its last commit as the marketplace:

```text
git clone https://github.com/augbastos/afkswitch
git -C afkswitch checkout d012e9c
claude plugin marketplace remove afkswitch
claude plugin marketplace add ./afkswitch
claude plugin install afkswitch@afkswitch
```

Removing the marketplace also removes the plugin and its saved options; set them again
after. 0.9 reads the state file 0.10 wrote, and 0.10 reads it again after an update.
If you set `CLAUDE_CLIENT_PRESENCE_FILE`, remove it first: 0.9 does not keep the `present`
file, so Claude Code could go on reading that you are here while you are away.

## Known problems

- On Windows, some Claude Code versions often fail to load any mod at startup
  (`failed to initialize Segmenter`). In an interactive session Claude Code shows the line
  `afkswitch: hooks module did not load`; there is no switch and `/afk` is unknown. The
  agent is unaffected and your saved presence does not change. Start the session again.
  This is a host bug
  ([anthropics/claude-code#116906](https://github.com/anthropics/claude-code/issues/116906));
  AFKSwitch does not work around it. The affected versions and counts are on the
  [compatibility page](docs/compatibility.md#known-host-problem).
- WSL has its own `~/.afkswitch` and does not share state with Windows.

## Coverage

What CI checks, what was run by hand, and what has no recorded run are all on the
[compatibility page](docs/compatibility.md). Nothing is called supported unless it is
recorded there.

## Privacy

The AFKSwitch plugin and CLI make no network request; no account, telemetry, server or
daemon. Your
note becomes part of each session that is told, so it reaches the model like the rest of
that conversation. See [privacy](PRIVACY.md) and [security](SECURITY.md).

[Changelog](CHANGELOG.md) · [Details](docs/details.md) · [Compatibility](docs/compatibility.md) ·
[Presence specification](spec/presence.md) · [Other agents](experimental/README.md) ·
[Support](SUPPORT.md) · [Contributing](CONTRIBUTING.md)

## Licence

MIT. See [LICENSE](LICENSE).
