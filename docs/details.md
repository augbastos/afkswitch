# AFKSwitch details

The [README](../README.md) is the short version. This page says how the mod works, lists
the files it keeps and helps when something does not look right. The on-disk rules are
in the [presence specification](../spec/presence.md).

## Commands and the switch

```text
/afk                       away, no note
/afk lunch, back at 2      away, with a note (up to 2048 characters)
/back                      back, and a local summary of your other sessions
/back ask                  also ask the sessions that need you, are busy, or moved
/back ask 3                ask the first 3 of them
/back ask all --yes        ask every other session (--yes: needed above 5)
/back ask api "my docs"    ask those sessions, by name or id; quote a name with spaces
                           when you give more than one
```

The switch sits above the prompt in the Claude Code CLI. `AFK  □■` is available, and
`AFK  ■□` with an orange border is away. In a terminal too short for the box, the switch
is one row without the border, and the cells still show the state. At 11 rows or fewer,
Claude Code leaves no room above the prompt and the switch does not show; `/afk` and
`/back` still work. A click does what
`/afk` or `/back` does without a note. Claude Code passes clicks to the switch only in its
fullscreen interface (`/tui fullscreen`); without it the switch shows the state but takes no
clicks. After a fullscreen start that ended early, Claude Code turns fullscreen off for later
starts on the machine and its debug log says `fullscreen disabled`. Running `/tui fullscreen`
in a session started without restricted settings turns it back on. While a change is being saved the box cannot be pressed
twice. A press that failed shows a red `not switched`, with the reason below it, until the
state next changes. A note that `/afk` refuses does not set it. Pressing it to go away when another session
or the CLI already went away (the switch was drawn before it heard) keeps that absence and
its note instead of replacing it. If the state file cannot
be read, the box is not clickable and shows `□□`, and a line beside it says why: written
by a newer AFKSwitch, out of reach, or broken (then `/afk` or `/back` starts a new file,
and keeps a copy unless the old one was empty).

The first time it runs in an interactive session, the switch shows three short lines of
onboarding. A press, a prompt, `/afk` or `/back` clears them. If you already have your own `/afk` or
`/back` skill or command, yours answers and a line under the switch says so.

`/afk-report` prints a link to the bug form on GitHub with the plugin version, the Claude Code
version, the operating system and the terminal's name filled in. It sends nothing and starts
no model turn. Typed while a turn is running, Claude Code may include the printed text in that turn.

## When a conversation is told

The mod reads `state.json` and compares it with what each conversation was last told
(see the [notice rule](../spec/presence.md#the-notice-rule)). It does that at these
moments:

| Moment | What happens |
|---|---|
| A session starts | Reads the state. A session that starts while you are away is told |
| You submit a prompt | Re-reads what the conversation was told, so resume, fork and `/clear` are handled |
| A turn starts | Told, also when no prompt started it (a background agent finished). A subagent or workflow agent is told in its own conversation |
| A batch of tool calls finishes | One file stat, before the next model request, for the main session or the subagent that ran them. If the file changed, the conversation is told |
| Claude Code's file watcher reports `state.json` changed | The switch shows it. The conversation is told at its next step |
| A compaction happens | The conversation that was compacted, main or subagent, is told again: the earlier note is gone from the model's view |
| You press the switch or run `/afk` or `/back` | The change is saved and shown. The session you used is told at its next step, like every other |

The file watcher belongs to Claude Code. The mod asks it to watch `state.json` when a
session starts. `/afk` and `/back` send nothing to other sessions (only `/back ask`
does). Nothing is written to an idle conversation, so switching several times leaves one
notice, about the last change, for its next step.
See [compatibility](compatibility.md) for what was tested. A subagent is told "back" only if it was told "away", so one that
started after you returned hears nothing.

If a conversation cannot be told (Claude Code refuses the note),
the switch shows a line saying so. A subagent that has ended is dropped without a line.
When a notice to a subagent cannot be delivered, what it was told before still stands, so
the next batch tries again.

The mod registers no hook on tool calls (`tool.call`, `tool.run`). Claude Code documents
that such a hook, even one that only passes the call on, turns off a web fetch's or web
search's move to the background, a served call's live output and Code Mode's wait for a
stopped result.

## What the model reads

```text
AFKSwitch (a plugin the user installed): the user is away since 2026-12-13 14:02 (UTC+00:00). Their note: "lunch". Being away changes no permission.
AFKSwitch: the user is back.
```

The note has its line breaks and repeated spaces collapsed and is cut to 300 characters.
It is a quoted string and a statement of fact. It gives no order.

## The state change

`/afk`, `/back`, the switch and the CLI all use the same transaction: check the note,
take the lock, read, write a temporary file, rename it over `state.json`, read it back,
then make the `present` file match, then release. Before it changes `present` for an
absence, before it replaces `state.json` and before the final `present` update, the writer
checks that it still holds the lock. One that stalled past the stale age and lost it before
a check saves nothing and says "another change took over while this one was stalled;
nothing was saved"; `present` is left to the writer that took over. The check narrows that
window but does not close it; the next change puts `present` right again. Until `state.json` is replaced, a failure
keeps the last valid state and says why. Once it is replaced, the change is saved: a
failure after that is a warning ("saved, but it could not be read back to check it",
"saved, but another change now holds the lock; the present file was left to it" or "saved,
but the present file could not be updated: <reason>"). The command still succeeds,
the CLI's JSON has a `warning` key (`null` when all went well) and the switch shows the
warning in the log. If the read-back shows a different state (another writer), it is a
failure and `present` follows the disk. A damaged file is copied to `state.json.corrupt-<time>` before it is
replaced, and `/afk` and `/back` say so (the mod prints the backup's file name; the CLI
prints its path in `backup`). A file written by a newer AFKSwitch is refused. Repeating a command, or
sending the same note again, changes nothing. A new note while you are away starts a new
generation, so sessions are told again. Every step is in the
[specification](../spec/presence.md#changing-the-state).

The mod and the CLI wait for the lock for different times (6 and 15 seconds). If you
see "another presence change is still in progress", something held the lock that long.
A folder that cannot be written is reported as such after about a second. A lock older
than 10 seconds is taken as left by a crash and removed by the one writer holding
`state.json.lock.break`, which looks again first, so a fresh lock is never removed.

## The `/back` summary

`/back` saves the state, then runs `claude agents --json --all` once (15 second limit,
with the plugin's own folder as working directory) and groups the other sessions by the
host's own report. A background session is grouped by its `state`, an interactive one by
its `status`:

| Group | Sessions in it |
|---|---|
| Needs you | Waiting for you (interactive) or blocked (background). The reason is shown when the host gives one |
| Busy | Working, and moved in the last 30 minutes (or the time is unknown) |
| Busy, no update for 30 min or more | Working, but the transcript has not changed for 30 minutes |
| Turn ended | The turn is over. Not necessarily finished: a question in plain text lands here |
| Failed or stopped | A background session that failed or stopped |
| No longer running | Sessions that moved during the absence and are gone now |

"Last moved" comes from the modification time of the transcript whose path each
interactive session saved in `sessions/<session id>`. `/back` deletes the file of a
session that is gone, only when the file is named as a session id (a UUID); any other file
in `sessions/` is left alone. An entry of an unexpected shape in the `claude agents`
output is skipped. If `claude agents` does not run, or a summary cannot be built, `/back`
still ends your absence.

With `declineWhileAway` on, a last line says what was declined while you were away, by session
and tool: `Requests declined (3): web (Bash 2, Edit 1)`. Each session keeps its own list in
`declined/<session id>`, and the first `/back` or press that shows the lists removes them. The
CLI's `back` does not show them, so they wait for the next `/back` or press. A session that is gone is named by the start of its id.

In an interactive session the summary is shown to you only and is not added to the
session's context. In `claude -p` it is part of the output.

`/back ask` builds on the same list. Its targets, if you name none, are in this order the
sessions that need you, busy ones, then ones that ended a turn and moved after you left,
at most 5. Within 15 minutes of coming back, by the switch or by `/back`, it still covers
the whole last absence: it looks at sessions that moved since that absence began. Later, it
looks at sessions that moved since you came back. When more exist, the reply says how many were left out and gives the command
(`/back ask <n> --yes`). A number takes that many from the same list. `all` takes every
other session. Names match the session name, id or the start of its session id. If more
than 5 sessions would be asked, nothing is asked until you repeat the command with `--yes`.

The command prints the cost: one turn here, up to N messages, that a target may hold or
refuse a message, and that a reply costs that session a turn. Then it submits a prompt to
the current session. That prompt asks the model to send this question to each target,
word for word, with the SendMessage tool: "The user is back. In a few lines: what did
you do while they were away, and what needs them?" Claude Code's own rules for messages
between sessions apply. Session names go into the prompt as quoted labels cut to 60
characters, marked as labels and not instructions. In a session with no person at it
(`claude -p`) `/back ask` is refused with exit 1 before anything changes: "/back ask needs
an interactive session; run /back there, or the CLI here". If the host drops the prompt,
the screen says "could not ask". If a send is refused or held, the turn tells you which one
and does not retry.

## Declining approvals while away

Off by default. With `declineWhileAway` on, the mod answers a permission request with a
decline when all of these hold:

- the session is interactive (not `-p`, not the SDK). The decline is at once, so it also
  covers a request you would otherwise have approved from Remote Control;
- the tool is not AskUserQuestion, EnterPlanMode or ExitPlanMode;
- no other hook decided the request already (the mod only adds a decision when none
  exists);
- a fresh read of the state says `afk`;
- fewer than 20 requests in this conversation were declined since the last tool that ran
  there. A declined call does not reset the count; a batch of tool calls in which any tool
  ran (it has a response) does. The count is read and updated with no wait in between, so
  requests that arrive together cannot pass 20, and it starts afresh whenever the presence
  changes (a new generation).

The message the model sees says the request was declined because you are away and chose
that. It is never an approval, and it changes no setting. Twenty declines in a row with no
tool that ran means the agent is stuck on something that needs you, so the native
prompt waits. Each conversation counts separately, including each subagent where Claude
Code reports which agent asked. What was checked live is on the
[compatibility page](compatibility.md).

The mod registers its `classic.PermissionRequest` and `classic.PostToolUse` hooks only when
this option is on. A tool that ran (PostToolUse) ends a run of declines; a declined call
never fires it. The option needs Claude Code to run the mod's `classic.*` hooks. If an
organization's policy stops user mods from doing so, the option does nothing (not checked
live), and the file watcher does
not run either, nor does the check after a batch of tool calls. Sessions are then told only
at a prompt or when a turn starts.
For a decline that always applies, use Claude Code's own `permissions.denyInsteadOfPrompting`
setting.

## Decorations

With `decorations` on, a small label shows beside the switch while you are away. Your
note is never drawn. If it opens with a known word (work, sleep, shop, travel and a few
others, in English and Portuguese), the label names that kind of absence. With no note,
a label from a fixed list shows. A note with no known word gets none. Anyone who can see
your screen sees the label. There is no animation.

## Files

| Path | What it is |
|---|---|
| `~/.afkswitch/state.json` | Schema version 2: `version`, `status`, `since`, `context`, `generation`. Unchanged since 0.5 |
| `~/.afkswitch/state.json.lock` | Held for milliseconds during a change |
| `~/.afkswitch/state.json.lock.break` | Held for milliseconds while a dead lock is removed |
| `~/.afkswitch/present` | Exists while `state.json` says available. Created by the first `/back`, removed by `/afk` |
| `~/.afkswitch/sessions/<session id>` | One small file per interactive session, and one for the first session of any kind that finds no state folder: the path of its transcript |
| `~/.afkswitch/declined/<session id>` | Only with `declineWhileAway` on: the tool's name, one line per declined request. Removed by the next `/back` |
| `~/.afkswitch/state.json.corrupt-<time>` | The old file, saved before a damaged one was replaced |
| `state.json.<unique>.tmp` | A change in progress. Leftovers older than an hour are removed |

`AFKSWITCH_STATE_DIR` replaces `~/.afkswitch`. It must be an absolute path to a folder. A
relative path, a file-system root (`/`) or a bare drive (a drive letter and a colon, with or without a slash) is refused: the mod
says "AFKSWITCH_STATE_DIR must be an absolute path to a folder" and changes nothing, and
the CLI fails with error `invalid_state_dir` (exit 1). On Windows the folder is under your user
profile. WSL has its own folder and shares nothing with Windows. When neither
`AFKSWITCH_STATE_DIR` nor a home variable gives a usable path, the mod says `no home folder
found for the state; set AFKSWITCH_STATE_DIR` and changes nothing. The CLI then falls back
to the operating system's own home lookup.

## The CLI

```text
python cli/afkswitch.py status [--json]
python cli/afkswitch.py afk [note words]
python cli/afkswitch.py back
```

It is one standard-library file for Python 3.9 or newer. It uses the same files and
rules, and never runs a model. `afk` and `back` print one ASCII JSON line and exit 0
(done), 1 (failed) or 2 (wrong usage). The JSON has a `warning` key: `null`, or the reason
for a change that was saved but could not be checked or finished. `status` prints one text line, or the state as JSON
with `--json`. A note can also be given with `--context TEXT` or `--context-stdin`. When a
broken state file was kept, `backup` holds the copy's path. On macOS and Linux it narrows
the state folder to mode 0700 on every change and creates the backup private from the
first byte. The mod does the same. Both narrow only the default `~/.afkswitch` or a folder
AFKSwitch created: a folder you named in `AFKSWITCH_STATE_DIR` keeps the mode you gave it. The CLI tells no session itself: running sessions learn of the change as
described above.

The other way to script it is `claude -p --tools "" --model haiku "/afk note"`. It needs a
signed-in Claude Code. A handled command prints an output that starts with `afkswitch:`, and
exit code 0 with it means the change was saved. Git Bash turns `/afk` into a file path: put
`MSYS_NO_PATHCONV=1` in front there.
If the mod did not load in that run, Claude Code sends the text to the model as a prompt:
a small paid turn that saves nothing (seen on Claude Code 2.1.346 on Windows). Check the
output before relying on it, or use the CLI, which never runs a model.

## Troubleshooting

- **No switch, and `/afk` is unknown.** The mod did not load. On Windows, Claude Code
  2.1.339 and later sometimes load no mod at startup (`failed to initialize Segmenter` in
  the debug log). The counts are on the
  [compatibility page](compatibility.md#known-host-problem). Your saved presence is intact
  and the agent works. Start the session again.
- **The switch shows a warning about older hooks.** Hooks from the old installer are in
  your settings. Run `python experimental/scripts/install.py --uninstall --host claude`
  from a clone of this repository. They decline approvals while you are away until then.
- **"another /afk or /back of yours answers first".** You have your own skill or command
  with that name. Rename it, or use the switch. If it is an old AFKSwitch skill, see
  "Upgrading" in the [README](../README.md#upgrading).
- **"could not be told about your presence".** Claude Code refused the note.
- **A session acts on old code after an update.** Restart it, or run `/reload-plugins`.
- **"not switched" in red.** The reason is under the box: a lock held too long, a state
  file from a newer version, or a folder that cannot be written.
- **A warning that starts "saved, but".** The change is saved. It could not be read back to
  check it, or the `present` file could not be updated. Run the command again.
- **`state.json.corrupt-<time>` files appear.** A damaged or old-format file was replaced.
  They can hold an old note. Delete them any time.
- **Other agents (Codex, Cursor, Copilot, Hermes, Antigravity).** See
  [`experimental/`](../experimental/README.md).
