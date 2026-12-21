# Security

## Scope

AFKSwitch tells agents whether you are away. It is not a permission system, a credential
manager, a sandbox or a security boundary. The note it writes is information for the
model, not an authorization.

The plugin and the CLI do not collect credentials, bypass authentication, raise
privileges, run a daemon, open a network listener, send telemetry or take destructive
actions.

## What the plugin does

The Claude Code plugin is a TypeScript mod. It runs inside Claude Code and starts only
short commands: one `claude agents --json --all` for the `/back` summary and, on macOS
and Linux, `chmod 700` on the state folder.

- It reads and writes the files in `~/.afkswitch/` (see [privacy](PRIVACY.md)). Every
  change takes a lock, writes a temporary file, renames it over `state.json` and reads
  it back. If anything fails, the last valid state stays.
- It writes one short note into a conversation's transcript when your presence changes.
  The note is a statement of fact and gives no order.
- 0.9 listed sessions with a ListAgents tool call that did not consult your permission
  rules. 0.10.0 makes no tool call on your behalf; `/back` runs `claude agents --json
  --all` itself, a read-only command that is also outside permission rules. It runs with
  the plugin's own folder as working directory, not the open project.
- `/back ask` opens one model turn that asks the model to send the question with Claude
  Code's SendMessage tool. Claude Code's own rules for messages between sessions apply.
  Session names go into that prompt as quoted labels cut to 60 characters. It is refused in
  a session with no person at it.
- An error in any hook falls back to Claude Code's own answer. A hook can still take time:
  a presence change waits up to 6 seconds for the lock. The cost of a failure is that a
  session may not be told about your presence.
- It registers no `tool.call` or `tool.run` hook, so it does not change how Claude Code runs a tool.
  It checks the state file once per batch of tool calls.

What was tested, and how, is on the [compatibility page](docs/compatibility.md). This page
makes no claim about it.

## Approvals

Presence is not permission. By default AFKSwitch does not touch approval requests.

With the option `declineWhileAway` on, a request that would wait for you is declined at
once while you are away, in an interactive session. That includes a request you would
otherwise have approved from Remote Control. The mod can only decline, never approve, so the
worst that a forged state file can do is make requests be declined. It leaves alone
AskUserQuestion and plan-mode prompts, sessions with no person at them, and any request
another hook already decided. After 20 declines in a row with no tool that ran in between,
it stops. With the option off the mod does not register this hook at all.

## The state file

Any program that can write your `~/.afkswitch` folder can change your presence. Keep the
folder private: on macOS and Linux the plugin and the CLI narrow it to mode 0700, except a
folder you named in `AFKSWITCH_STATE_DIR` that already existed (see [privacy](PRIVACY.md)).
`AFKSWITCH_STATE_DIR` must be an absolute path to a folder; anything else is refused. A
writer checks that it still holds the lock before each change it makes, so one that stalled
past the stale age and lost the lock normally saves nothing; the check narrows that window
but does not close it (see the [specification](spec/presence.md)). A forged note reaches the model as a quoted string, cut to 300
characters. The note rules are in the [specification](spec/presence.md).


## Experimental code

`experimental/` holds frozen adapters for other agents. Its installer is the only code in
this repository that edits another program's files. It shows a diff first and asks, unless
you pass `--yes`. It refuses to install for Claude Code. It is not exercised against current
hosts.

## Reporting a vulnerability

Please open a private GitHub security advisory for the repository. Do not include
secrets, tokens, credentials or sensitive personal data in a public issue. For other bugs,
use GitHub Issues.
