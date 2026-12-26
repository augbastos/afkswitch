# Privacy

The AFKSwitch plugin and CLI make no network request. They have no account, telemetry,
server or daemon. They do not sell or share data and need no credentials.

`/afk-report` only prints a link to this project's bug form on GitHub. The link carries the plugin
version, the Claude Code version, the operating system and the terminal's name (`TERM_PROGRAM`), and
you can read all of it. The plugin sends nothing. Opening the link gives GitHub those four values, and
an issue exists only if you submit the form.

## What it stores

Everything is in `~/.afkswitch/` (or the folder in `AFKSWITCH_STATE_DIR`), on your machine:

- `state.json`: your status (`afk` or `available`), the time it began, your optional note
  (up to 2048 characters) and a change counter. Schema version 2.
- `state.json.lock`: exists for a few milliseconds while a change is written.
- `present`: an empty file that exists exactly while `state.json` says available. `/back`
  (or the switch) creates it and `/afk` removes it. With no state file yet there is none.
- `sessions/<session id>`: one small file per interactive Claude Code session, and one for
  the first session of any kind that finds no state folder (that write makes it). It holds
  the path of that session's transcript and is used only to tell when the session last
  moved. `/back` removes the file of a session that is no longer running, only when the file
  is named as a session id; any other file there is left alone.
- `declined/<session id>`: only with `declineWhileAway` on, one line per declined request:
  the tool's name, never the command or the file it was about. The next `/back` (or the switch)
  shows them to you and removes the file.
- `state.json.corrupt-<time>`: a copy of a state file that was damaged or in an old
  format, made before it is replaced. It can hold an old note. Delete it any time.

The mod also writes one marker to Claude Code's own plugin store (`onboardingVersion`),
so the first-run lines show once.

## What reaches the model

When you go away, one short note is written into the transcript of each conversation
that is told: the time, and your note in quotes, cut to 300 characters. The model reads
it as part of that conversation. Auto mode's classifier sees it too. Do not put a secret
in a note. Agent hosts process transcripts under their own terms and privacy policies,
and AFKSwitch does not control that.

When you return, conversations that were told you were away get the line `AFKSwitch: the
user is back.` The earlier note stays in their transcript. Your note goes nowhere else,
and nothing is sent between sessions on `/afk` or `/back`.

`/back` runs `claude agents --json --all` once (with the plugin's own folder as working
directory) and shows the session names and states to you only. That command is Claude Code
itself, under Claude Code's own terms. On screen this summary is not added to the session's
context. In a non-interactive run (`claude -p`) it is part of the command's output. The
summary also appears in the session transcript as the command's output, and in Claude
Code's debug log when debug logging is on.

`/back ask` is different on purpose. It opens one model turn in the current session that
asks the model to send one fixed question (it holds no note) to the sessions you chose,
with Claude Code's SendMessage tool. The names (quoted, cut to 60 characters) and ids of
those sessions are in that turn.

## What it reads

- The state files above.
- The `hooks` key of your user settings, once at session start, to warn you when hooks
  from an older install are still there. Nothing from it is stored or sent.
- With `declineWhileAway` on, the tool name of each approval request that would wait for
  you. It is kept in `declined/` until you return, and never sent.

## Who can read the folder

On macOS and Linux the plugin and the CLI narrow the folder to mode 0700 (with `chmod
700`) every time they change the state, but only when it is the default `~/.afkswitch` or
AFKSwitch created it. A folder you named in `AFKSWITCH_STATE_DIR` keeps the mode you gave
it. `AFKSWITCH_STATE_DIR` must be an absolute path to a folder. A relative path, a
file-system root (`/`) or a bare drive (a drive letter and a colon, with or without a slash) is refused and nothing is changed. The
CLI creates its files, including the backup copy, with mode 0600.
If `chmod` cannot run, the folder keeps the host's default mode: run `chmod 700
~/.afkswitch` yourself on a shared machine. On Windows the folder inherits your profile's
permissions, and AFKSwitch never widens them.

## The scripts

`cli/afkswitch.py` uses only the standard library and no network modules. The code in
`experimental/` for other agents does the same and sends nothing anywhere. It is frozen
and not exercised against current hosts.

## Changes to this policy

If a future version adds a network service, telemetry, an account or stored data outside
the folder above, this policy changes before that version is released.
