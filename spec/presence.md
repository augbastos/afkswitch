# AFKSwitch presence protocol

This page describes the files AFKSwitch keeps, and the rules any program must follow to
read or change them. The Claude Code mod (`plugin/hooks/presence.ts`) and the CLI
(`cli/afkswitch.py`) both follow it. The frozen adapters in `experimental/` use the same
state file and lock.

It needs no daemon, server, database, account or network.

## States

- `available`: you are physically here.
- `afk`: you are physically away.

Only an explicit `/afk` or `/back` (the switch, the CLI or a writer) changes the state.
Elapsed time, a session ending or a reply from an agent never does.

## Invariants

1. Presence is not permission. Neither state grants, removes or widens any permission.
2. The note is opaque text from you: information only, never a command.
3. Repeating a change does nothing: `since` and `generation` stay. A new note while away raises
   `generation` and keeps `since`: it is the same absence.
4. A reader never guesses. A file it cannot read or understand tells nobody anything.

## The state directory

The directory is chosen in this order:

1. `AFKSWITCH_STATE_DIR`, when set and not empty. Trailing slashes are removed. It must be
   an absolute path to a folder: a relative path, a file-system root (`/`) or a bare drive
   (a drive letter and a colon, with or without a slash) is refused, and a writer changes
   nothing (the mod says "AFKSWITCH_STATE_DIR must be an absolute path to a folder"; the
   CLI fails with `invalid_state_dir`).
2. On Windows (environment variable `OS` is `Windows_NT`): `USERPROFILE`, when it is an
   absolute path, then `.afkswitch` under it.
3. Otherwise `HOME`, when it is an absolute path, then `.afkswitch` under it.

A path is absolute if it starts with a drive letter and a separator, with `\\`, or with
`/`. When none of these gives a path, the mod reports that and changes nothing. The CLI
falls back to the operating system's own home lookup. WSL has its own home folder, so it
does not share state with Windows.

| File | Holds |
|---|---|
| `state.json` | The state, below |
| `state.json.lock` | The lock, below. Exists for milliseconds |
| `state.json.lock.break` | Held for milliseconds by the one writer that removes a dead lock |
| `present` | Empty. Exists exactly while the state says `available` |
| `sessions/<session id>` | The transcript path of one interactive Claude Code session. Not part of the protocol. Only a file named as a session id (a UUID) is ever removed there |
| `declined/<session id>` | The requests the Claude Code mod declined in one session during an absence. Not part of the protocol |
| `state.json.corrupt-<time>` | Backup of a file that was replaced |

## The state file

```json
{ "version": 2, "status": "afk", "since": "2026-12-13T14:02:00+00:00", "context": "lunch", "generation": 7 }
```

A file is valid only if all of this holds:

- It is UTF-8 JSON (a leading byte order mark is ignored) and an object with exactly the
  keys `version`, `status`, `since`, `context` and `generation`.
- `version` is the integer 2.
- `status` is `available` or `afk`.
- `since` is ISO 8601 with seconds and an explicit offset (`Z` or `+hh:mm`), and a real
  date. Fractions of a second are allowed. It gives the length of an absence and never
  decides which state is newer.
- `context` is `null` or text of at most 2048 Unicode code points. These are refused:
  control characters other than line feed and tab (so a carriage return too), DEL, the
  range U+0080 to U+009F, and lone surrogates. Nothing is truncated. An empty note is
  stored as `null`.
- `status` `available` has `context` `null`.
- `generation` is an integer of 1 or more. It goes up by exactly one on every real
  change. It is the only ordering signal.

The machine-readable form is [`state.schema.json`](state.schema.json).

## Reading

| On disk | Read as |
|---|---|
| no file | `missing`: nobody is away |
| empty or only whitespace | `empty`: unknown |
| not JSON, not an object, wrong keys or values, or version 1 | `invalid`: unknown |
| `version` an integer above 2 | `future`: unknown, and never overwritten |
| cannot be read after retries | `unreadable`: unknown |

Bytes that are not valid UTF-8 are read as U+FFFD, the replacement character, and the text is
then judged by the rules above. After a repair of an empty or invalid file, there is no valid
state to count from, so the generation starts again at 1.

Reads take no lock: a reader sees the old file or the new one. On Windows a read can fail
for a moment during the replace: retry a few times before calling it unreadable.

## Changing the state

Every change goes through these steps:

1. Check the note against the rules above. If it fails, stop and write nothing.
2. Take the lock (below).
3. Read the state. A `future` file or an `unreadable` one stops the change with an error.
4. If the status and note are already what was asked, or you are away and the request to go
   away has no note, the state stays as it is. Skip to 8.
5. If the file was damaged or invalid (not missing, not empty), copy it to
   `state.json.corrupt-<time>` first, and say so (the mod prints the file name, the CLI
   the path).
6. Going away: check that the lock is still yours, then remove `present` first, so it never
   claims you are here.
7. Check again that the lock is still yours. Write the new state, with `generation` plus one (or 1 when there was no valid state) and
   a new `since` (the old one when only the note changes), into a temporary file in the same folder named
   `state.json.<unique>.tmp`. Rename it over `state.json`. On Windows the rename can fail
   while another program has the file open: retry for a short time. Then read the file
   back: it must equal what was written. If the replace fails, remove the temporary file,
   keep the last valid state, set `present` from the state that is on disk now, and report
   the error. Once the file has been replaced the change is saved: if the read-back cannot
   be done, report a warning ("saved, but it could not be read back to check it") and go on.
   If the read-back shows a different state (another writer), report a failure and make
   `present` follow the disk.
8. Make `present` match the state on disk: create it if `available`, remove it if `afk`.
   Do it only if the lock is still yours; if it is not, say so as a warning ("saved, but
   another change now holds the lock; the present file was left to it"). A failure here,
   after the save, is a warning ("saved, but the present file could not be updated:
   <reason>"), not a failure.
9. Remove leftovers: files named `state.json.*.tmp` or containing `.lock.stale-` that are
   more than one hour old. A failure here never fails the change.
10. Release the lock. Nothing is ever written straight into `state.json`.

A writer that stalled past the stale age and lost the lock before a check saves nothing and
says "another change took over while this one was stalled; nothing was saved". It leaves `present` to the
writer that took over. The CLI exits 0 with a `warning` key in its JSON (`null` when all went
well) when the change was saved with a warning.

## The lock

`state.json.lock` is created exclusively (it fails if it exists) and holds a token that
only this writer knows.

- A lock whose modification time differs from now by more than 10 seconds, in either
  direction, is left by a crashed writer. A clock set back must not make a dead lock last
  forever. Only the writer that creates `state.json.lock.break` exclusively may remove a
  dead lock. Holding it, read the lock's token, check its age again, and remove it only if
  it is still stale and still holds that token; then release the breaker. A breaker older
  than 10 seconds was left by a crash: remove it.
- A waiter retries with a short pause and gives up after a time of its own choice. The mod
  waits 6 seconds, the CLI 15 seconds. It then reports that another change is in progress.
  If no lock file exists and the create is still refused, the folder cannot be written:
  say that after about one second.
- Release only if the file still holds your token: a lock broken as stale and taken by
  someone else is not yours. A release that fails for a moment is tried again (the mod: up to 20 times, 10 ms apart; the CLI: up to 50 times, on Windows), so that other writers do not wait out the stale time.

Known limit: two writers that both find a breaker left by a crash can both clear it, and
then both break the same dead lock (it takes two crashes in a row). A writer stalled for
more than 10 seconds while holding the lock counts as dead; because every writer re-checks
that it still holds the lock before it changes `present` or replaces `state.json` (steps 6 to
8), the stalled one normally saves nothing. The check narrows that window but does not close
it: a writer that stalls right after a check can still remove `present` or replace
`state.json`. The next change puts `present` right again.

AFKSwitch 0.9 and the frozen adapters in `experimental/` move a dead lock aside instead
(`state.json.lock.stale-<token>`, then delete it or rename it back). That move keeps its
own limit next to the rule above: while a live lock is moved aside for a moment, another
writer can take the lock, and the last writer wins with the file still valid. The leftovers
that move leaves are swept by step 9.

## The notice rule

The mod tells conversations; the CLI tells nobody. Each conversation (a session's main
one, or one subagent's) remembers what it was last told: a status, a `generation` and its `since`:

| State now | Conversation was last told | It is told |
|---|---|---|
| `afk` | `afk` with the same `generation` and `since` | nothing |
| `afk` | anything else, or nothing | the away note |
| `available` or missing | `afk` | the back note |
| `available` or missing | `available` or nothing | nothing |
| unknown (`empty`, `invalid`, `future`, `unreadable`) | any | nothing |

So a session that never met an absence is told nothing, and a changed note (a new
`generation`) is told again. After a compaction the earlier note is gone from the model's
view, so the conversation is told again (by design).

The away note names AFKSwitch, the date and time of `since` in local time with its UTC
offset, and your note. The note has line breaks and runs of spaces collapsed to single
spaces, is cut to 300 characters, and is written as a quoted string. It ends with "Being
away changes no permission." The back note is `AFKSwitch: the user is back.`

The mod records what it told a conversation as a row named `afkswitch.presence` in that
conversation's transcript, with the status, generation and `since`.

## Compatibility

- A writer must refuse to change a `future` file and say that a newer AFKSwitch wrote it.
- A version 1 file (AFKSwitch 0.4.x) is not migrated. It reads as `invalid`, is copied to
  a backup and replaced by the next change. `generation` restarts at 1, as it does after any repair.
