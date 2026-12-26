# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.10.0] - 2026-12-26

AFKSwitch for Claude Code is now a native TypeScript mod in `plugin/`. It needs Claude
Code 2.1.333 or later and no Python.

### Changed

- The plugin is the only thing a Claude Code user installs. It has no Python, no hook
  processes and no skills. One mod for Windows, macOS and Linux.
- Approval requests are no longer declined while you are away. That is now the option
  `declineWhileAway` (off by default). When on, it never approves anything, and it leaves
  alone AskUserQuestion and plan-mode prompts, sessions with no person at them and any
  request another hook already decided. After 20 declines in a row with no tool call that
  ran in between, it stops and the native prompt waits. The declining and the cases it
  leaves alone were checked live against real prompts on Windows, except plan-mode
  prompts, sessions with no person at them and the 20-decline stop, which only the mod
  tests cover.
- Agents get one short note per conversation when you go away, and a one-line note on
  your return only if they were told you were away. Subagents and workflow agents are
  told in their own conversation. A session that never met an absence gets nothing.
- `/afk` and `/back` send nothing to other sessions (only `/back ask` does). Open sessions
  show a change through Claude Code's file watcher, and each agent is told at its next step:
  a prompt, the start of a turn or the end of a batch of tool calls. Nothing is written to an
  idle conversation. Checked live with three interactive sessions on Windows.
- `/back` no longer asks every session for a report. It shows a local summary built from
  `claude agents --json --all`, with no model turn. The old behavior is now `/back ask
  [n | all | names] [--yes]`: one turn in this session that asks the model to send one
  fixed question to up to 5 sessions with Claude Code's SendMessage tool. Delivery to
  another interactive session was checked live on Windows: it is addressed by name.
- `/afk` and `/back` say when a broken state file was kept as a backup.
- Playful labels beside the switch are off unless the option `decorations` is on, and the
  switch no longer animates.
- The switch is drawn only in the Claude Code CLI. In a terminal too short for the box it
  takes one row without the border.
- Other agents' adapters moved to `experimental/` from 0.9 with three changes: the
  installer refuses to install for Claude Code, uninstalling one host keeps the shared
  command, and the state helper keeps the `present` file. Unlike the mod and the CLI, the
  helper still migrates a version-1 state file. They install only through
  `python experimental/scripts/install.py`. The Codex marketplace route is gone.
- On macOS and Linux the plugin and the CLI narrow the state folder to mode 0700 on every
  change, when it is the default `~/.afkswitch` or a folder AFKSwitch created, and the CLI
  creates a backup file private from the first byte.
- A dead lock is removed only by the writer holding `state.json.lock.break`, which looks
  again first, so a fresh lock that took its place is never removed. 0.9 moved a dead lock
  aside and could give it back to the wrong writer.
- The plugin and the CLI judge a state file the same way, checked on one shared set of 58
  files: hour 24, minute 60, offset `+05:60` and Feb 30 are refused by both, `2.0` is read as
  the integer 2 by both, and a file nested too deep is a broken file, not a crash.
- The `/back` summary on screen is one row per line, and messages no longer repeat the
  plugin's name.
- The CLI moved to `cli/afkswitch.py`. It is one standard-library file outside the plugin.
- The mod registers no `tool.call` or `tool.run` hook, because Claude Code documents that
  such a hook turns off a web fetch's or web search's move to the background, a served
  call's live output and Code Mode's wait for a stopped result. An agent in the
  middle of a turn learns of a change from one stat of the state file at the end of each batch
  of tool calls.
- With `declineWhileAway` on, the return summary lists what was declined while you were away,
  by session and tool. Only the tool's name is kept, on this machine, until you return.
- `declineWhileAway` registers its hooks only when it is on. It declines at once while you
  are away in an interactive session, which includes a request you would have approved from
  Remote Control. The count of 20 declines is read and updated with no wait in between, so
  requests arriving together cannot pass it, and it starts afresh when your presence
  changes. Only a tool that ran resets it: Claude Code's `PostToolUse`, which a declined
  call never fires (checked live).
- A writer that stalled past the stale age and lost the lock saves nothing ("another change
  took over while this one was stalled; nothing was saved") and leaves `present` to the
  writer that took over. It re-checks the lock before it changes `present` for an absence,
  before it replaces `state.json` and before the final `present` update; a save whose last
  check fails says "saved, but another change now holds the lock; the present file was
  left to it". The checks narrow the window, they do not close it. This replaces "the last
  writer wins".
- Once `state.json` is replaced, the change is saved. A failure after that is a warning
  ("saved, but it could not be read back to check it" or "saved, but the present file could
  not be updated: <reason>"), not "not switched". The CLI exits 0 and its JSON has a
  `warning` key (`null` when all went well). A read-back that shows a different state is a
  failure, and `present` follows the disk.
- `AFKSWITCH_STATE_DIR` must be an absolute path to a folder. A relative path, a file-system
  root or a bare drive is refused (the CLI: error `invalid_state_dir`, exit 1).
- `/back` removes the pointer of a session that is no longer running only when the file is
  named as a session id; any other file in `sessions/` is left alone.
- `/back ask` within 15 minutes of coming back still covers the whole last absence. In a
  session with no person at it (`claude -p`) it is refused with exit 1 before anything
  changes.
- An entry of an unexpected shape in `claude agents --json --all` is left out of the
  summary (its session keeps its pointer), and a summary that cannot be built never makes
  `/back` fail.
- Pressing the switch to go away when another session or the CLI already went away keeps
  that absence and its note. When a notice to a subagent cannot be delivered, the next
  batch tries again.
- The warning "another /afk or /back of yours answers first here" now points to "Upgrading"
  in the README, which says how to find and remove old AFKSwitch skills.
- The old installer's `--uninstall` removes a skill folder only when it is identical to
  what was installed. An edited one is moved to `afkswitch-backup-<UTC time>/` next to the
  skills folder. A full uninstall keeps the shared app folder and the `afkswitch` command
  while any host could not be undone, and says so. A host file that is not plain JSON and
  holds no AFKSwitch hook no longer blocks the uninstall. Installing again moves an edited
  skill aside the same way, and uninstalling one host leaves the skills another one still uses.
- Changing the note while away keeps when the absence began, so `/back` gives its whole length.
  `/afk` with no note while away keeps the note.
- A session that was open when the plugin was installed (`/reload-plugins`) follows changes made
  elsewhere: until Claude Code watches the state file for it, the mod looks at the file every 2
  seconds.
- `/back ask` takes a name with spaces, and quoted names when there is more than one. It says
  which name matched nothing, and the start of a session id counts only from 8 characters.
- "No longer running" counts only sessions that moved during the absence. A conversation left by
  `/clear` and the sessions of another Claude Code profile are not counted.
- With no state file the switch shows `□■`: nobody is away. `□□` now only means that the state
  cannot be read.
- The first-use lines go away with `/afk` and `/back` too, and on the main screen, which takes
  no clicks, they name the commands.
- The CLI writes UTF-8, so `status` can be piped on Windows with any note. `--context-stdin`
  takes Windows line ends. `--help` prints the usage.
- CI: the final `ci-passed` job accepts a skipped safety job on a push or a manual run.

### Added

- Options `declineWhileAway` and `decorations`, set in `/config` or at install.
- `/back ask`, the explicit and paid way to ask other sessions what they did.
- `/afk-report`: prints a link to the bug form with your versions, system and terminal filled in. It sends
  nothing and starts no model turn.
- A file `~/.afkswitch/present` that exists while `state.json` says available
  (`/back` creates it, `/afk` removes it, and there is none before the first `/back`), for Claude Code's
  `CLAUDE_CLIENT_PRESENCE_FILE` setting. Its effect on phone notifications is not verified.
- A small file per interactive session in `~/.afkswitch/sessions/`, used only to tell when
  a session last moved. `/back` removes it once the session is gone.
- A warning line on the switch when hooks from an older install are still in your settings.

### Removed

- The four Python hooks, the `afk` and `back` skills, the long guidance text sent to
  sessions, and its ledger and report formats.
- `AFKSWITCH_KEEP_PROMPTS`. Approvals are no longer declined by default.
- Migration of a version 1 state file (AFKSwitch 0.4.x). Such a file is now backed up to
  `state.json.corrupt-<time>` and replaced.
- The capability matrix, the adapter guide, the opt-in model evals, the validation and
  packaging scripts, the history page and the version 1 state schema.

### Security

- 0.9 listed sessions with a ListAgents tool call that did not consult your permission
  rules. 0.10.0 makes no tool call on your behalf; `/back` runs `claude agents --json
  --all` itself, a read-only command that is also outside permission rules.

### Known problems

- On Windows, Claude Code 2.1.339 and later sometimes loads no mod at startup (`failed
  to initialize Segmenter`): 9 of 24 interactive starts on 2.1.346, 3 of 48 on 2.1.354, none
  of 12 on 2.1.333. Reported as [anthropics/claude-code#116906](https://github.com/anthropics/claude-code/issues/116906); see
  [compatibility](docs/compatibility.md).

## [0.9.0] - 2026-11-17

### Added

- `python scripts/install.py` wires every agent it finds to the one presence file: Claude Code, Codex, Hermes Agent, Cursor, GitHub Copilot CLI and Antigravity CLI, and prints the call a local-model agent (Ollama and others) makes before each turn. It shows a diff for every file and asks before writing, keeps the file's own formatting, backs files up, refuses anything it cannot parse safely, and `--uninstall` removes exactly what it added. It replaces `install.ps1`.
- The `afkswitch afk|back|status` command, for any terminal or an OS keyboard shortcut.
- Hook support for Hermes Agent (`pre_llm_call`, every model call while away), Cursor and GitHub Copilot CLI (`sessionStart`), and `PostToolUse` for Codex. None is live-verified yet; the matrix gains a Live-verified column and a host claims sync only after a dated live check.

## [0.8.2] - 2026-11-17

### Changed

- While a click saves, the switch's cells flash in place instead of showing `saving…`, so the box keeps its shape and nothing around it is cut off.
- A click marks the change in this session's transcript again (`/afkswitch:afk` or `/afkswitch:back`) the moment it lands, without waiting for or stopping the running turn.
- A failed switch shows a short red `not switched` instead of the away orange, and the first-run lines describe the box as drawn.
- The label beside the switch reads only the opening words of your note and ignores hyphenated words, so a note about the agent's work ("finishing the sleep-tracker refactor") no longer shows `💤 sleeping`. The emoji stay.
- Monthly grouped Dependabot version updates for the CI's actions, npm and pip pins.

### Fixed

- Sessions kept waiting for you while away: the session where you clicked, and sessions told by the hooks, got only the short presence event. They now also get the skill's guidance (keep working on everything already authorized; queue only what needs you), the same text `/afk` sends.
- While away, a command that only mentioned the state helper (`git push … # afkswitch_state.py`) or chained another command onto it skipped the approval decline and left the session waiting. Only the helper's own run is left alone now.
- The click runs Python from the plugin's folder instead of the open project, where a planted `python` could be picked up on Windows, and a busy state answers at once instead of retrying every interpreter for up to 45 seconds.
- The state helper releases its lock only while it still owns it, so a holder that stalled past the stale timeout cannot remove the next holder's lock.
- If the session's own name is unknown, peers get the return notice without a status request to a nonexistent address.
- After a tool call the presence hook reads the transcript only when the state changed in the last 10 minutes.
- The weekly host check pins its actions to the same commits as the main CI.
- SECURITY.md describes everything the switch now does in its own session.

## [0.8.1] - 2026-11-16

### Fixed

- A click on the switch tells every live local session at once again, both when you leave and when you come back. It sends the same message `/afk` or `/back` sends (keep working and queue decisions while away; present them on return), straight from the switch, with no model turn here.

## [0.8.0] - 2026-11-16

### Changed

- A click on the switch takes effect at once, even in the middle of a long turn. It runs the state helper itself instead of queueing `/afk` or `/back`, which waited until the session was idle and left the switch on `saving…`. A click starts no model turn.

### Added

- In Claude Code the presence hook also runs after each tool call (`PostToolUse`), so a turn already running learns of a click at its next tool call.
## [0.7.1] - 2026-11-11

### Changed

- The README says exactly what the switch runs by itself: one slash command per click, a `command.run` listener for its own command, and a read of the home folder path.

## [0.7.0] - 2026-11-11

### Fixed

- The presence note is no longer repeated on almost every prompt in a busy session: the sync hook widens its transcript window (256 KiB, 4 MiB, 64 MiB) until it finds the last note.
- A leftover lock file that cannot be removed no longer makes `/afk` and `/back` spin forever; they give up after 15 seconds with `state is busy`.
- On Windows the switch reads the same home folder as the state helper when `HOME` and `USERPROFILE` differ.
- `install.ps1` refuses to overwrite or delete an `afk` or `back` folder that is not an AFKSwitch skill.
- The one-time onboarding is spent only where it is shown.

### Changed

- While you are away, sessions are told not to make a call that would open the host's own approval prompt: they defer that one step and keep going, and stop only when everything left needs you.
- In Claude Code, an approval prompt that opens while you are away is declined instead of left waiting, with a note to defer that step and keep working. It never approves anything. `AFKSWITCH_KEEP_PROMPTS=1` keeps the prompts.
- Presence notes print the context as one quoted JSON string (`context: "sleep"`), so context text cannot pose as part of the note.
- The switch module now also draws in the Claude Code desktop app (covered by module tests; not yet checked by eye there).
- While you are away, a small label beside the switch names the kind of absence found in your `/afk` text (sleeping, at work, shopping, traveling). With no text at all, an idle label shows now and then for 8 seconds, its emoji blinking for the first 3. The text itself is never drawn.
- A CI job is added to run the switch module tests on Linux, Windows and macOS.
- The plugin archive no longer carries the README pictures.
- Queue human decisions while AFK without stalling independent authorized work; review them together on return and include their count in status replies.

## [0.6.8] - 2026-10-19

### Changed

- The OpenAI plugin package declares `requires_local_executor`, so the directory lists
  AFKSwitch as Desktop only: its skills run a bundled Python script on your computer.

## [0.6.7] - 2026-10-13

### Changed

- A click anywhere inside the switch's box toggles it, not only on the cells. A button
  takes no color, so "away" now shows as an orange border instead of an orange word.

## [0.6.6] - 2026-10-02

### Fixed

- Keep the switch pending while its command is queued, and confirm the saved state after the command's turn finishes instead of showing a premature failure.

## [0.6.5] - 2026-10-02

### Added

- One-time onboarding lines explain the switch and optional command context, dismissed on the first prompt or switch press.

### Changed

- Human transition text replaces `!`: dim `saving…` while pending and orange `not switched — try /afk or /back` on failure.

## [0.6.4] - 2026-10-02

### Changed

- Before first use, the neutral switch is pressable and starts AFK when no state file exists; unreadable or invalid state remains neutral and cannot be pressed.
- Reworked the README around installation and first use, with verified marketplace module loading on Claude Code 2.1.287 and the current plugin directory limitation.
- Replaced the README demo image with a four-step capture showing present, AFK notification, continued peer work and reporting, and return.

## [0.6.3] - 2026-10-02

### Changed

- New logo and plugin icon: the Claude Code switch itself, a bordered box with an orange AFK and the away cells. README art follows it, and the README switch cells now match the terminal.

## [0.6.2] - 2026-10-02

### Changed

- The switch module no longer names a local variable `h`, the name JSX compiles to; the plugin directory's policy check blocked 0.6.0 and 0.6.1 for it. No behavior change.

## [0.6.1] - 2026-10-02

### Changed

- The switch module is written in the form the Claude plugin directory can review: plain function declarations receive `$`, and registrations no longer chain an error fallback (the engine already skips a hook that throws).
- The README states which events the switch hooks and which commands it runs.

## [0.6.0] - 2026-10-01

### Added

- `/back [optional context]` returns opaque event context while available state keeps context null.
- Independent state, sync, notify and fanIn capabilities; a one-shot generic local-agent sync reference.
- Session awareness, portable event blocks, sync and cross-host conformance, and opt-in local model evals.
- Read-only SessionStart and UserPromptSubmit hooks for Claude Code; experimental Codex hooks and a static Antigravity PreInvocation adapter.
- Compact terminal AFK switch above the Claude Code prompt on builds with function hooks; clicks invoke the existing explicit skills with no context and confirmed state remains the only truth.
- The switch requires loading via `--plugin-dir` or `CLAUDE_CODE_PLUGIN_DIRS`; directory and marketplace installs retain text skills and read-only sync hooks, but cannot load the switch until Anthropic enables modules for installed plugins.
- Function-hooks UI tests for known/unknown states, captured click intent, concurrency and failures; visualSwitch and visualSwitchSurfaces capability declarations.

### Changed

- Reject unsafe controls, ESC sequences, CR/CRLF and lone surrogates; allow LF/tab and preserve stdin verbatim.
- Each skill ships a byte-identical standalone helper. `sleep` and `work` are ordinary context, not presets.
- Presence remains separate from reachability, permission and agent execution; only `/back` ends AFK, without timeout.
- State protocol remains v2, including existing reset and migration semantics. All plugin manifests now declare 0.6.0.
- Conformance fixture matrices invoke the real helper entry point in-process; subprocess CLI smoke tests and the lock-removal concurrency mutation remain.
- Remove Codex hook pointers from default manifests; Codex and Antigravity sync=false until verified in a live host. Experimental hook files still ship.
- Package and validate the function-hooks module alongside command hooks; exclude UI tests from the archive. Capability tables in details, spec and adapter docs include visual support; the root README remains unchanged in this change.

## [0.5.2] - 2026-09-30

### Changed

- The Claude plugin description is one line, "AFKSwitch by augbastos — Tell your agents when you're away and when you're back.", because the directory shows it on one line. No behavior change.

## [0.5.1] - 2026-09-30

### Changed

- The Claude plugin description now reads "AFKSwitch by augbastos" / "Tell your agents when you're away and when you're back." No behavior change.

## [0.5.0] - 2026-09-30

### Changed

- **State protocol v2.** `~/.afkswitch/state.json` gains `generation`, a counter that goes up
  by one on every real change and orders presence without trusting clocks. Repeating `/afk`
  with the same context, or `/back`, keeps both `since` and `generation`.
- The state is written only by a bundled standard-library Python 3.9+ helper
  (`skills/afk/scripts/afkswitch_state.py`; `/back` reaches it through a shim). It validates
  input, takes an `O_EXCL` lock file, writes a temp file with `fsync` and an atomic rename,
  reads the result back, and only then lets the skill notify anyone. Without Python the
  skills say `state helper unavailable (python not found)` and change nothing.
- Peer messages start with `[AFKSwitch g<G>]`; a session that already saw a newer generation
  ignores an older message. Status replies start with `afkswitch-status g<G>`, so a reply to
  an earlier `/back` is shown as late instead of being counted. Reports show `g<G>`.
- Context over 2048 characters is refused with a clear message instead of being saved or
  cut. The `/afk` skill tells the model to copy the context itself, never rebuild, shorten
  or summarize it, and to stop when the helper refuses it.
- A malformed state file is kept as `state.json.corrupt-<time>` before it is replaced; a
  state file from a newer AFKSwitch is never overwritten (`unsupported state version N`).
- Privacy wording: "AFKSwitch runs no server and makes no network requests of its own.
  Messages between sessions travel through the host's own mechanisms and are governed by
  the host." replaces broader claims in the README and PRIVACY.md.
- The README no longer says every session is told; it says which ones the host could reach.

### Added

- `conformance/`: executable state tests (including 60 concurrent transitions and a check
  that they fail without the lock), notify and fan-in scenarios with a pure reference
  checker, and a README saying what PASS means per level.
- `adapters/capabilities.json` (the one support matrix, rendered into the docs by
  `scripts/validate.py --write`) and `adapters/README.md` for adapter authors.
- `docs/compatibility.md`: only versions actually run.
- CI on Linux, Windows and macOS (validation, packaging, conformance, Python 3.9 floor) and a
  weekly check against the latest Claude Code and Codex CLIs.

### Migration

Nothing to do. A version 1 state file from 0.4.x is migrated to version 2 on the next
`/afk` or `/back` (generation starts at 1); nothing needs deleting. Python 3.9+ must be on
`PATH`.

## [0.4.1] - 2026-09-27

### Added

- Claude plugin manifest: display name `AFKSwitch`, an icon (`.claude-plugin/icon.svg`,
  generated by `scripts/make-logo.py`), and documentation, support, privacy and terms links.

No behaviour change: `/afk`, `/back`, the state file and the Codex adapter are identical to 0.4.0.

## [0.4.0] - 2026-09-27

### Changed

- Renamed the product from `claude-session-presence` to **AFKSwitch**, keeping the prototype's commits in the repository history.
- Reduced the public product to the universal `/afk [optional context]` + `/back` contract.
- Reframed Claude Code as the first/reference adapter rather than the product identity.
- Moved portable presence state to `~/.afkswitch/state.json` with a versioned, host-neutral schema.
- Removed `/live` and `/broadcast` from the AFKSwitch product surface; their history remains in Git.
- Removed personal-environment policy from the public skills and kept only portable presence, authorization, physical-blocker, and native-first semantics.
- Added explicit capability levels for adapters: state-only, notify, and fan-in. Claude Code is fan-in; Codex is state-only.
- Kept the semantics proven in the first overnight dogfood run: `/back` subscribes with the native one-shot `notify_when_idle` and reads its own session name as the reply address; `/afk` reports discovered / notified / not notified and lists who does **not** know; peers classify needs as remote-blocking, non-urgent, or physical-blocking and record deferred steps in one `BLOCKED FOR HUMAN` line; `sleep` and `work` stay as optional presets.
- A message the host reports as held for approval or refused counts as not notified (Claude Code 2.1.283 delivery notices).
- When one human action releases several sessions, `/back` lists it first with the sessions it releases, and never triggers that action itself.

### Added

- Portable plugin manifest (`plugin.json`) with Codex interface metadata.
- Claude Code plugin manifest and a plugin catalog for direct install from this repository.
- Codex skill metadata (`agents/openai.yaml`): Codex only, implicit invocation disabled.
- Host-neutral presence specification and JSON Schema.
- MIT license, privacy policy, security policy, support, terms, contributing guide, and project history.
- README section disclosing everything the plugin reads, writes, and sends.
- Short README (install, three rules, one example, disclosure); details moved to `docs/details.md`.
- Pixel-art logo (`assets/`, generated by `scripts/make-logo.py`), shown in the README and
  used as the plugin icon.
- CI validation, Windows installer smoke test, issue templates, PR template, and a plugin
  archive builder (`scripts/package.py`).
- Validation gates for manifest field limits, archive layout, relative Markdown links, explicit-only skills, and the CHANGELOG section of the current version.

### Fixed

- Codex CLI 0.156 loads plugin skills only from `.codex-plugin/plugin.json`; the plugin now ships that manifest alongside the portable `plugin.json`, and `validate.py` keeps the two in step. Codex docs and example prompts use the qualified `$afkswitch:afk` / `$afkswitch:back`, the only form verified to reach the plugin skill.
- `/back` could copy the context label from its report template instead of the saved state (seen once: `AFK (sleep)` after `/afk work`). Report templates now use placeholders filled only from the state and the run.
- CI ran twice per push to a PR branch (`push` and `pull_request`); it now runs once.

### Notes on earlier entries

Entries before 0.4.0 describe the private `claude-session-presence` prototype, including
behavior tied to its author's own environment (a work-roster lookup, a password-manager
signing workflow) that AFKSwitch does not ship.

### Security

- AFK/back explicitly remain presence signals, never permission or authorization changes.
- The reference design remains backend-free: no AFKSwitch server, account, telemetry, daemon, database, listener, or polling loop.

## [0.3.1] - 2026-09-27

### Fixed

- `/live` frontmatter was invalid YAML (an unquoted `: ` in the description), so the skill
  listing and autocomplete showed no real description. The description is now quoted and
  short. No behaviour change.

## [0.3.0] - 2026-09-27

### Changed

- `/afk` now means only **physically away**: remote availability through Remote Control
  stays possible, often intermittent. Sessions keep full progress and never depend on an
  immediate answer. They classify what they need as REMOTE-BLOCKING (ask once through
  Remote Control, don't wait), NON-URGENT (group, keep going) or PHYSICAL-BLOCKING (only
  that sub-step waits for `/back`). The old instruction "do not message him while he is
  gone" is gone.
- Running `/afk` changes no session setting. Model, effort and fast mode may change
  during AFK (on request, by an authorised rule or for an operational reason), but each
  change is confirmed against the session's real state and reported before → after; a
  mismatch is flagged and an unconfirmed value is `UNKNOWN`. New `/live power` prints
  every live session's model | effort | fast mode. Auto Mode and permission mode stay.
  A message from the user during AFK is normal interaction and does not end it; only
  `/back` does.
- The state file gains `physical_presence`, `remote_presence`, `current_context` and
  `expected_physical_return` (an estimate for planning, with its source). The control
  may fill them from the author's work-roster tool, read-only and only with what it reports.
  The user's own estimate outranks an inferred one.
- `/afk work` reads as intermittently reachable instead of "may take several hours to
  answer".

## [0.2.0] - 2026-09-27

### Added

- `/live` lists only the live local sessions, as `name — status`. Its "The rule" section
  is the single definition of a live session: a local Claude Code row (`interactive`),
  in a running state, and never Remote Control, cloud, another machine, a subagent or
  anything `offline`.

### Changed

- `/afk`, `/back` and `/broadcast` read and apply that rule instead of messaging every
  `ListAgents` peer. Offline and stale Remote Control rows, including one that shares a
  live session's name, are no longer targets. Nothing else in their behaviour changed.

## [0.1.2] - 2026-09-21

### Added

- `/back` now leads its report with the vault when any session reports a credential- or
  vault-shaped blocker, above every other section — one line naming which sessions a
  single unlock releases.

  The reasoning is the same one the AFK policy is built on, inverted: the policy spends
  its whole effort avoiding a credential prompt with nobody at the machine, which makes
  `/back` the one moment a human is guaranteed to be there and the prompt is safe. A
  locked vault is also usually the cheapest blocker to clear, since one unlock releases
  every session at once.

  It tells, and never unlocks. Unlocking needs the user's body, not a command, and
  `/back` will not trigger a signing operation to force the prompt: on Windows each
  sub-shell needs its own authorization from the app, so a prompt raised by a tool call
  authorizes a shell that is about to exit. Repeating that produces a row of prompts and
  no unlock. A service-account helper is not a substitute either — it bypasses the app
  by design and so cannot sign.

  It also does not act on the other sessions: no retry messages, no committing their
  staged work. One unlock re-arms the signing window and each session picks it up on its
  own next attempt. When nothing is blocked on credentials, the line does not appear.

## [0.1.1] - 2026-09-21

**No functional changes.** This release exists to record that 0.1.0 survived its first
real overnight, multi-session run — it was dogfooded, not just tested.

### First overnight dogfood

`/afk sleep` at 01:53, `/back` at 10:15 — 8h 21m, across four live peer sessions
working on unrelated projects.

- **Broadcast:** the AFK message was delivered to all four sessions; all four were
  reached, none was unavailable.
- **Recovery:** `/back` was answered by all four, each in the requested
  `dir:/needs-user:/completed:/running:/other-blockers:` shape. Replies arrived
  asynchronously over ~2 minutes and consolidated `Needs you now` first, as specified.
- **`notify_when_idle` earned its place.** All four idle notices fired, which is what
  separated "this report is final" from "still working" — with no polling, no re-sends
  and no held-open turn.
- **The absence policy held under a real failure.** The password-manager signing key expired
  mid-run. Three independent sessions each hit it, and each **staged the work and
  stopped** rather than raising a vault-unlock prompt on a sleeping user's machine.
  None bypassed signing. That is precisely the behaviour `/afk sleep` exists to produce,
  and it was exercised by accident rather than by design, which is evidence that the policy transmits intact.
- No hooks, daemon, watcher or polling loop were involved at any point.

### Validated only partially

The overnight `/back` ran in the **same session** that had run `/afk`. The
"`/back` from any terminal" property was exercised during testing — a second session
read the global state written by the first — but has not yet been exercised in a real
overnight cycle. Worth repeating from a different terminal before treating it as proven
in the field.

## [0.1.0] - 2026-09-21

First implementation: three tiny skills that provide broadcast and human presence
semantics on top of Claude Code's native cross-session messaging.

### Commands

- `/broadcast <message>` — relays one message **verbatim** to every reachable peer
  session, wrapped as `[User broadcast] ...` and nothing more. Multi-line preserved.
  Stateless: never reads or writes presence.
- `/afk` — user is away. No return time assumed.
- `/afk sleep` — user is sleeping. Extra emphasis on causing no interaction that could
  wake them: nothing that lights a screen, raises a window, or leaves a dialog open
  overnight.
- `/afk work` — user is away at work; may take hours to answer.
- `/afk <free text>` — passed through verbatim as context.
- `/back` — user returned. Clears the state, announces, requests status, consolidates.

### Absence policy

While AFK, sessions continue safe autonomous work but defer anything that may require
authentication, elevation, credentials or physical user interaction.

- They keep reading, analysing, coding, fixing, testing, reviewing, researching,
  documenting and running already-authorized local work, and do not message the user
  while he is away — it keeps for `/back`.
- They defer anything that could predictably raise an interactive prompt: a password manager or
  any vault unlock, Windows password / PIN / Hello / fingerprint / face, passkey, UAC or
  elevation, credential or browser auth popup, interactive OAuth or device
  authorization, MFA/2FA or phone push approval, or any physical confirmation.
- **They do not run a command just to find out whether it prompts.** A reasonable chance
  is enough to defer; by the time a prompt is open the screen is already lit.
- AFK never grants permissions. Not for a destructive action, deploy, merge,
  publication, production change, purchase, outbound external message, anything
  irreversible, or credentials not already held.
- A blocked step blocks only itself. Independent work finishes, and the session records
  `BLOCKED FOR USER: <task> — stopped at <point> — needs <interaction> — resume with: <command>`.
- `/back` does not authorize either. Deferred steps may be reconsidered, not executed:
  "I need elevation to continue. Ready when you are."

### Global presence

- Presence belongs to the user, not to a repository or terminal. `/afk` from any session
  notifies all reachable sessions; `/back` from **any** session — not necessarily the
  same one — returns and collects status.
- No owner: the `/afk` terminal may be closed before `/back` runs.
- Minimal shared state at `~/.claude/session-presence/state.json`
  (`status`, `mode`, `since`, `message`), so a session that never saw the `/afk` can
  still report how long the user was gone. Plain file, read and written only by these
  skills.
- Idempotent: `/afk` twice, `/back` twice, and `/back` with no prior `/afk` all work.
  A missing or corrupt state file is never an error.

### `/back` output order

`Needs you now` → `Completed while AFK` → `Still running` → `Other blockers` →
`No reply yet`. The first section collects everything blocked on a password manager, a password,
PIN, Windows Hello, UAC or elevation, MFA, a passkey, a login, a credential, a
confirmation or a human decision, each with where it stopped and how to resume.

### Design constraints held

- **Hooks added by this plugin: 0.** No `hooks` key in the manifest, no hook file, no
  background process, nothing on a timer. The state file did not change this.
- Built entirely on the native `ListAgents` and `SendMessage` tools, verified against
  Claude Code 2.1.278. No daemon, server, database, socket, watcher or custom protocol.
- No password-manager integration, no credential handling, no control over Windows lock state,
  no elevation check, no prompt detection. The skill transmits policy; sessions apply it.
- At most one copy per target per invocation. Retry only after a confirmed failure, at
  most once, reported as `retried once`.
- Failure isolation: one bad target never cancels delivery to the rest. Every report
  closes with discovered / delivered / failed.
- `/back` is bounded by the turn, never by a polling loop, and uses the native one-shot
  `notify_when_idle` to distinguish a silent session from a slow one.

### Installation

- `install.ps1` installs the skills to `~/.claude/skills/` so they answer to the bare
  command names in any session on the machine, regardless of repository or working
  directory; `-Uninstall` removes them.
- `.claude-plugin/plugin.json` — the same three skills as a plugin.

### Known limitations

- The broadcast reaches sessions alive at that moment. Sessions started afterwards are
  not notified and nothing makes them read the state file on startup — that would need a
  `SessionStart` hook, excluded by design. The state record itself survives.
- `ListAgents` exposes no working directory or repository, so sessions appear as short
  handles (`api-1f`). `/back` works around it by asking each session for its own `dir:`.
- Delivery is not readership; cloud and Remote Control sessions never report back.
