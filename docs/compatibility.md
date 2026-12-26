# Compatibility

This page says what is checked, and what has been run. Anything not under "Recorded
results" has no recorded run, and nothing here is called "supported".

## What CI checks on every pull request

Defined in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml). This describes the
jobs; the results are on the repository's Actions page.

| Job | What it checks |
|---|---|
| Mod | `claude plugin test` and `claude plugin validate --strict` on the plugin and on the marketplace manifest, with two exact, lockfile-pinned Claude Code versions: the floor 2.1.333 (`.github/ci/floor`) on Linux and a pinned current one (`.github/ci`, moved by Dependabot) on Linux and macOS. Not on Windows, where the host problem below makes the test kit fail to start now and then |
| State and CLI | The mod's state code (run by Node) and the CLI against real files, on Linux, Windows and macOS (Apple Silicon); Python 3.13 on all three, and 3.9 on Linux |
| Install | On Linux, Windows and macOS: install the 0.9.0 tree from a local marketplace, update it to the change under test, check the installed version and that no 0.9 Python hook or skill file is left, then uninstall |
| Experimental adapters | The frozen adapters' tests, on Linux |
| Safety | On pull requests, a scan for secrets and critical effects against the base revision's policy. A change to the checks themselves then waits for the maintainer's approval |

The weekly workflow ([`weekly.yml`](../.github/workflows/weekly.yml)) runs the plugin
checks and the install check against the latest Claude Code, and type-checks the mod
against the type declarations Claude Code publishes. Only `latest` runs there.

## Recorded results

2026-12-13, local runs (not GitHub Actions). "Live" means a real, signed-in Claude Code
with throwaway settings, state folder and project; "simulated" means Claude Code's own
mod test kit.

Windows:

- Mod tests on Claude Code 2.1.333 and 2.1.354 (simulated host). On 2.1.346 they passed in
  earlier runs, then the test kit failed to start in 8 tries in a row (the host problem below).
- State and CLI tests on real files, including writers of the mod and the CLI at once.
- Install 0.9 -> update -> uninstall in a throwaway config.

Linux:

- State and CLI tests on real files, including the folder mode 0700.
- Mod tests on Claude Code 2.1.346, twice.
- Install 0.9 -> update -> uninstall on 2.1.346.

2026-12-23, local runs, all passing:

- Windows: mod tests and install 0.9 -> update -> uninstall on 2.1.354 and 2.1.356; state tests;
  CLI tests on Python 3.9 and 3.13; the experimental adapters' tests.
- Linux: mod tests on 2.1.333, 2.1.356 and 2.1.357; install 0.9 -> update -> uninstall on 2.1.356
  and 2.1.357; state tests; CLI tests on Python 3.9 and 3.13; the experimental adapters' tests.

Live on Windows, Claude Code 2.1.346, interactive sessions in a terminal:

- `/afk` typed while a task ran, and the switch pressed while it ran: the state changed at
  once and the task went on to the end with no error.
- Three open sessions followed a change made elsewhere on their switch. A busy one was
  told between two tool calls; an idle one got no turn, and the note waited for its next
  prompt. `/back` grouped a session with an open question under "Needs you".
- After `/clear` the new conversation was told again. A session closing left the state and
  `present` as they were.
- `/back ask <name>` reached another interactive session, which replied.
- Approval requests, each in its own session: with no option, a request while away
  showed the native prompt. With `declineWhileAway` on, a request while away was declined
  with the AFKSwitch message, and a request while present showed the native prompt. Left
  alone with the option on and away: an AskUserQuestion prompt, auto mode, an allowed tool,
  a user's own PermissionRequest hook that allowed, and a deny rule. AFKSwitch approved
  nothing in any case.
- With `declineWhileAway` on, three requests declined in one interactive session were listed by
  `/back` in another, by tool, and the list was then removed. A local stand-in for the model
  asked for the tools.
- A project skill named `afk` answered `/afk`; the switch showed the warning and still
  worked.

Live on Windows, Claude Code 2.1.346, the switch on screen in interactive sessions. The
real terminal output was painted on a dark and on a light background and compared with the
state file at each step:

- Both states: `□■` with the default border, `■□` with the orange one; a fresh state
  `□□` (now `□■`) with the three onboarding lines, gone after the first click.
- A click showed the saved state in about 0.2 s, also while a model turn ran, and the turn
  went on. A change made by the CLI or by another session showed in an idle session in
  under 1 s. Three sessions agreed after each change.
- `/back` said `back after` once, with the summary under it; a click to come back showed
  the same summary.
- Terminal sizes 80x24, 60x20 and 200x50 drew the box; 40x14 drew the one-row form, which
  a click also flipped.
- On Claude Code 2.1.351, 12 rows still drew the switch and a click flipped it. At 10 and
  11 rows the mod drew but Claude Code gave the band no room, so no switch showed.
- After `/clear`, a compaction, a restart and a resume the switch showed the saved state.
- On 2.1.351, installed from the marketplace in a throwaway profile: one switch once the mod
  loaded (one start lost it to the host problem below and was repeated), and each click saved
  one change in about 0.1 s. No Python process ran under any of these sessions.
- Upgrade and rollback on 2.1.351, in a throwaway profile with its own home folder:
  the 0.9 plugin updated to 0.10.0 through the marketplace, kept the state 0.9 wrote (away,
  with its note), and the switch showed it. Hooks and skills from the old installer showed
  both warnings until `experimental/scripts/install.py --uninstall --host claude` removed
  them; it kept the other settings and moved an edited skill to a backup folder. Serving
  0.9 again and running `claude plugin update` went back to 0.9.0, and each version read
  the state the other wrote. The clone route under "Upgrading" in the README also went back
  to 0.9.0.
- A press waiting on another writer's lock kept the old state on screen; when it gave up
  it showed a red `not switched` with the reason, and the next change cleared it. A
  read-only folder, a broken file and a file from a newer version showed `□□` and the
  reason, and wrote nothing.
- Optional labels: `💤 sleeping` for a note about sleep, none for a note with no keyword.

2026-12-21, Claude Code 2.1.354 on Windows, interactive sessions in a terminal with throwaway
profiles. A local stand-in answered in place of the model, so every model request was counted;
how a real model acts on the note was not part of this run. Clicks were sent to the terminal
as mouse events:

- The switch, `/afk`, `/back` and subagents added no model request. `/back ask` made one, and
  none when no session had anything to report.
- A click showed the saved state in 0.1 to 0.4 s, idle or during a tool call; a second session
  followed in about 0.6 s.
- Subagents started before, during and after an absence each got the note once or not at all,
  as they should.
- After `--resume`, `--continue`, `/clear`, two manual compactions and an automatic one, the
  switch showed the saved state and the agent was told once. This version still lists the note
  from before a compaction, which made an earlier build of 0.10.0 skip telling it again.
- Coming back while a compaction runs, and a compaction inside a subagent: each conversation
  was told what it needed, once (`claude -p` with a local stand-in for the model).
- Five changes while a session sat idle left one note at its next step.
- An approval request behaved the same with and without the plugin, in manual and in auto
  mode. With `declineWhileAway` on it was declined while away and shown again after `/back`.
- Three sessions at once: one switch each, no duplicate command, no extra process. Uninstalling leaves the state folder in place.

2026-12-22, Claude Code 2.1.333, 2.1.354 and 2.1.356 on Windows, interactive sessions in throwaway
profiles, not signed in:

- `/afk`, `/afk-report`, `/back`, `/back ask` with an unknown name and a click, at 120, 100, 90
  and 44 columns.
- Installed from a local marketplace into an open session, then `/reload-plugins` (2.1.354): the
  switch followed three changes made by the CLI.

Live on Windows, Claude Code 2.1.346, `claude -p`:

- `/afk` and `/back` took no model turn (about 1.5 to 1.8 s each).
- The note reached a new session, a resumed session (once per change), a forked session,
  the session after a compaction, a subagent and a workflow agent, and a session that was
  killed and resumed.
- A 40-tool-call run of 17 minutes, beside the same run with no plugin: same result, same
  time, no tool error, one note, about 2.5% more cost. One run each.
- Concurrent `/afk` and `/back` from the mod and the CLI: every change got its own
  generation and `present` matched the state at the end.
- A broken, newer or unreadable state file, a dead or live lock, a folder that cannot be
  written, no Python, no `claude` on PATH and a mod that does not parse: Claude Code kept
  working, and AFKSwitch either recovered or said why it could not switch.
- With the mod not loaded, `claude -p "/afk note"` went to the model as a small turn and
  saved nothing.

Live on Windows, Claude Code 2.1.333: `/afk`, the note in a new session, `/back`.

A change reaches an agent in the middle of a turn through one stat of the state
file at the end of each batch of tool calls (`classic.PostToolBatch`), before the next
model request. The mod registers no `tool.call` or `tool.run` hook: Claude Code documents
that such a hook, even one that only passes the call on, turns off a web fetch's or web
search's move to the background, a served call's live output and Code Mode's wait for a
stopped result. The earlier per-tool-call fallback was replaced for that reason. Live
evidence for the new fallback:

Live on Windows, Claude Code 2.1.346, interactive sessions:

- A note added at the end of a batch reaches the model in its next request, in the same
  turn. A session busy with a multi-step task got the away note between two tool calls.
- A shell command running in the foreground moved to the background when a message arrived,
  the same way with no plugin, with a probe that only passes `tool.call` on, with a probe on
  `PostToolBatch` or `PostToolUse`, with the build before this change and with this one.
- A call a `PermissionRequest` hook declined is listed in the batch with the decline as its
  response, and `PostToolUse` does not fire for it; a call that ran fires `PostToolUse`.
  That is why a run of declines ends only on `PostToolUse`.
- Not reproduced: a web search's move to the background. With no plugin at all, the searches
  ended in about 8 seconds and never moved, so the effect Claude Code documents for a
  `tool.call` hook could not be measured here. Served calls' live output and Code Mode were
  not tested.

Simulated clock (mod tests): absences of 8, 12, 20 and 24 hours with a tool call every 15
minutes give one note, no write, no new process, and the right duration on `/back`. This
is a simulation, not an absence of real hours.

A real absence: 2026-12-23, Windows, Claude Code 2.1.354, an earlier build of 0.10.0, 20 hours and
39 minutes. Two interactive sessions worked during it. Each was told once when it began and once
when it ended, and the one that compacted twice was told again after each compaction.

## No live check recorded

- The organization-policy case, where user mods' `classic.*` hooks do not run.
- The stop after 20 declines in a row (mod tests only).
- The `present` file with Remote Control or phone notifications.
- macOS with a real host.
- Linux in an interactive session.

The mod needs Claude Code 2.1.333 or later, the floor declared in
`plugin/.claude-plugin/plugin.json`.

## Known host problem

On Windows, Claude Code 2.1.339 and later sometimes loads no mod at startup, with `failed
to initialize Segmenter` in the debug log. With a minimal mod and `claude -p`: 0 of 180
starts on 2.1.332, 2.1.333, 2.1.336 and 2.1.337, then 5 of 40 on 2.1.339, 6 of 40 on 2.1.345
and 17 of 120 on 2.1.346. In interactive sessions with AFKSwitch: 9 of 24 starts on 2.1.346, 0 of 12 on
2.1.333. Versions 2.1.340 and 2.1.341 were not measured; 2.1.338 and 2.1.342 to 2.1.344
are not on npm. In an interactive session Claude
Code shows `afkswitch: hooks module did not load`; there is no switch and `/afk` is
unknown. The agent works and the saved presence does not change. Start the session again.
The same versions also fail now and then in `claude plugin test` and `claude plugin
validate` (`embedded asset is missing or corrupt`), and a turn can fail before the model
runs with `Failed to format a number.` even with no plugin installed. On 2.1.351, 2 of 8 interactive starts ended on their own with AFKSwitch and 2 of 8 without
it; one of each said `failed to initialize DateTimeFormat`. On 2.1.354, 3 of 48 interactive starts
loaded no mod with AFKSwitch and 3 of 48 with a minimal mod, and 1 and 2 more ended on their own (1 of 24
with no plugin). After such a
start Claude Code turned fullscreen off for later starts on the machine, so the switch showed
but took no clicks until `/tui fullscreen`. It is a host bug, reported as
[anthropics/claude-code#116906](https://github.com/anthropics/claude-code/issues/116906), and AFKSwitch does not work around it. On Linux, 2.1.346 ran the mod tests twice with no
such failure; macOS was not tried.

## Other agents

Codex, Cursor, GitHub Copilot CLI, Hermes Agent and Antigravity CLI have hook files,
skills and an installer under [`experimental/`](../experimental/README.md). They are
frozen. They use the same state file and lock. They are tested with synthetic input in
the Experimental adapters job, and have not been run against current versions of those
agents. No live check is recorded for any of them, and nothing here claims that an agent
learns your presence.

## Recording a live check

Add the host version, the date, the system and what you saw under "Recorded results". For
the Claude Code mod:

1. Install the plugin from the marketplace and restart.
2. Click the switch, or run `/afk lunch`. In a second session, send a prompt and check
   that the model can quote the note.
3. Run `/back`. Check the summary. In the second session, check that the model can say
   you are back.
4. Uninstall with `claude plugin uninstall afkswitch@afkswitch`.
