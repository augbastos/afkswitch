// Presence state, the rule that decides who is told, and the return summary.
// Every function that takes `$` uses only $.fs, $.env, $.clock, $.session.info and $.process.run,
// so the Node test in test/state.fs.test.ts runs the same code against real files.
import type { EngineInterface } from 'claude-code'

export type Status = 'afk' | 'available'
export type State = { version: 2; status: Status; since: string; context: string | null; generation: number }
export type Read =
  | { kind: 'ok'; state: State }
  | { kind: 'missing' }  // no file yet: nobody is away
  | { kind: 'unknown'; why: 'empty' | 'malformed' | 'invalid' | 'future' | 'unreadable' }
/** What a conversation was last told: the `data` of its newest presence row. */
export type Row = { status: Status; generation: number; since?: string | undefined }  // rows from before 0.10.0 have no `since`
/** `warning`: the state was saved, and something after that failed (the `present` file, the read-back). */
export type Outcome =
  | { ok: true; changed: boolean; state: State; previous: State | null; backup: string | null; warning: string | null }
  | { ok: false; error: string }

export const MAX_CONTEXT = 2048
const SINCE = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(?:Z|[+-](\d{2}):(\d{2}))$/
const LOCK_STALE_MS = 10_000  // a transition holds the lock for milliseconds; older means a crash
const LOCK_WAIT_MS = 6_000    // inside the time a hook is allowed; a crashed holder is broken as stale on the next try
const ORPHAN_MS = 3_600_000
const STALE_SESSION_MS = 30 * 60_000

// ------------------------------------------------------------------ pure

export function contextProblem(context: unknown): string | null {
  if (context === null) return null
  if (typeof context !== 'string') return 'the note must be text'
  let length = 0
  for (const ch of context) {
    const point = ch.codePointAt(0) ?? 0
    length++
    if (point >= 0xd800 && point <= 0xdfff) return 'the note holds a broken character'
    if ((point < 0x20 && ch !== '\n' && ch !== '\t') || (point >= 0x7f && point <= 0x9f)) return 'the note holds a control character'
  }
  return length > MAX_CONTEXT ? `the note is ${length} characters; the limit is ${MAX_CONTEXT}` : null
}

/** A real calendar time with seconds and an offset: the same verdict as the CLI's datetime.fromisoformat. */
function validSince(since: unknown): boolean {
  const m = typeof since === 'string' ? SINCE.exec(since) : null
  if (!m) return false
  const n = (group: number): number => Number(m[group] ?? 0)
  const y = n(1), d = n(3)
  const leap = y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0)
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][n(2) - 1] ?? 0
  return y >= 1 && d >= 1 && d <= days && n(4) <= 23 && n(5) <= 59 && n(6) <= 59 && n(7) <= 23 && n(8) <= 59
}

export function parseState(raw: string): Read {
  const text = raw.charCodeAt(0) === 0xfeff ? raw.slice(1) : raw
  if (text.trim() === '') return { kind: 'unknown', why: 'empty' }
  let o: Record<string, unknown>
  try { o = JSON.parse(text) } catch { return { kind: 'unknown', why: 'malformed' } }
  if (o === null || typeof o !== 'object' || Array.isArray(o)) return { kind: 'unknown', why: 'invalid' }
  if (Number.isInteger(o.version) && (o.version as number) > 2) return { kind: 'unknown', why: 'future' }
  const valid = Object.keys(o).sort().join() === 'context,generation,since,status,version'
    && o.version === 2
    && (o.status === 'afk' || o.status === 'available')
    && validSince(o.since)
    && contextProblem(o.context) === null
    && !(o.status === 'available' && o.context !== null)
    && Number.isInteger(o.generation) && (o.generation as number) >= 1
  return valid ? { kind: 'ok', state: o as State } : { kind: 'unknown', why: 'invalid' }
}

/** The one rule, per conversation: what it must be told now, given what it was last told. */
export function due(read: Read, last: Row | null): 'away' | 'back' | null {
  if (read.kind === 'unknown') return null
  if (read.kind === 'ok' && read.state.status === 'afk')
    return last?.status === 'afk' && last.generation === read.state.generation
      && (last.since ?? read.state.since) === read.state.since ? null : 'away'
  return last?.status === 'afk' ? 'back' : null
}

const two = (n: number): string => String(n).padStart(2, '0')

/** Local wall time with its offset, so the reader never has to guess a zone. */
export function clock(iso: string, withDate = false): string {
  const d = new Date(iso)
  const offset = -d.getTimezoneOffset()
  const abs = Math.abs(offset)
  const day = withDate ? `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ` : ''
  return `${day}${two(d.getHours())}:${two(d.getMinutes())} (UTC${offset < 0 ? '-' : '+'}${two(Math.floor(abs / 60))}:${two(abs % 60)})`
}

export function duration(ms: number): string {
  const seconds = Math.max(0, Math.floor(ms / 1000))
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes}m`
  const hours = Math.floor(minutes / 60)
  return hours < 24 ? `${hours}h ${minutes % 60}m` : `${Math.floor(hours / 24)}d ${hours % 24}h`
}

/** The text a model reads. It names its source, states a fact, and gives no order. */
export function noticeText(what: 'away' | 'back', state: State | null): string {
  if (what === 'back' || state === null) return 'AFKSwitch: the user is back.'
  const note = (state.context ?? '').replace(/\s+/g, ' ').trim()
  const short = [...note].slice(0, 300).join('')
  return `AFKSwitch (a plugin the user installed): the user is away since ${clock(state.since, true)}.`
    + (short ? ` Their note: ${JSON.stringify(short)}.` : '')
    + ' Being away changes no permission.'
}

export type Agent = { sessionId?: string; id?: string; name?: string; status?: string; state?: string; waitingFor?: string }
export type Summary = { text: string; others: Agent[]; active: Agent[] }

/**
 * Groups the host's own session list. `seen` maps a session id to its transcript's last
 * change (null: unknown); `since` is when the absence began. `active` lists the sessions
 * that need the user, are busy, or moved during the absence, in that order: the default
 * targets of `/back ask`.
 */
export function summarize(agents: Agent[], seen: Map<string, number | null>, gone: number, self: string, since: number, now: number): Summary {
  const label = (a: Agent): string => a.name || (a.sessionId ?? a.id ?? '?').slice(0, 8)
  const groups: Record<string, string[]> = { needs: [], busy: [], quiet: [], ended: [], failed: [] }
  const others = agents.filter(a => a.sessionId !== self)
  const waiting: Agent[] = [], working: Agent[] = [], moving: Agent[] = []
  for (const a of others) {
    const moved = seen.get(a.sessionId ?? '') ?? null
    // `state` is what a background session means; `status` is only what its process is doing now.
    if (a.status === 'waiting' || a.state === 'blocked') {
      groups.needs?.push(a.waitingFor ? `${label(a)} (${a.waitingFor})` : label(a))
      waiting.push(a)
    } else if (a.status === 'busy' || a.state === 'working' || a.state === 'running') {
      if (moved !== null && now - moved > STALE_SESSION_MS) groups.quiet?.push(label(a))
      else groups.busy?.push(moved === null ? `${label(a)} (activity unknown)` : label(a))
      working.push(a)
    } else if (a.state === 'failed' || a.state === 'stopped') {
      groups.failed?.push(label(a))
    } else {
      groups.ended?.push(label(a))
      if (moved !== null && moved >= since) moving.push(a)
    }
  }
  const active = [...waiting, ...working, ...moving]
  const lines: string[] = []
  const add = (title: string, names: string[] | undefined, note = ''): void => {
    if (names?.length) lines.push(`  ${title} (${names.length}): ${names.join(', ')}${note}`)
  }
  add('Needs you', groups.needs)
  add('Busy', groups.busy)
  add('Busy, no update for 30 min or more', groups.quiet)
  // Never "finished": a session that asked its question in plain text also lands here.
  add('Turn ended', groups.ended, ' (not necessarily finished: a question asked in plain text shows up here)')
  add('Failed or stopped', groups.failed)
  if (gone > 0) lines.push(`  No longer running: ${gone}`)
  return { text: lines.length ? lines.join('\n') : '  No other session.', others, active }
}

// ------------------------------------------------------------------ files

function sleep($: EngineInterface, ms: number): Promise<void> {
  return new Promise<void>(done => { $.clock.after(ms, () => done()) })
}

// The host already names the plugin in a reply: its own `afkswitch: ` inside an error would say it twice.
const message = (err: unknown): string => String((err as { message?: unknown })?.message ?? err).replace(/^afkswitch: /, '').slice(0, 200)
const absolute = (path: string): boolean => /^([A-Za-z]:[\\/]|\\\\|\/)/.test(path)

/** AFKSWITCH_STATE_DIR, else `.afkswitch` under USERPROFILE (Windows, when absolute) or HOME. The CLI uses the same rule.
 *  An override that is relative, or names a drive or file system root, is refused: null. */
export async function stateDir($: EngineInterface): Promise<string | null> {
  const set = await $.env.get('AFKSWITCH_STATE_DIR')
  if (set) {
    const dir = set.replace(/[\\/]+$/, '')
    return absolute(set) && dir !== '' && !/^[A-Za-z]:$/.test(dir) ? dir : null
  }
  const profile = (await $.env.get('OS')) === 'Windows_NT' ? await $.env.get('USERPROFILE') : undefined
  const home = profile && absolute(profile) ? profile : await $.env.get('HOME')
  return home && absolute(home) ? `${home.replace(/[\\/]+$/, '')}/.afkswitch` : null
}

export async function readState($: EngineInterface, dir: string): Promise<Read> {
  const file = `${dir}/state.json`
  for (let attempt = 0; ; attempt++) {
    try { return parseState(await $.fs.read(file)) } catch {
      // A writer replacing the file can refuse a read for a moment on Windows.
      try { if (!(await $.fs.exists(file))) return { kind: 'missing' } } catch { /* try again */ }
      if (attempt >= 5) return { kind: 'unknown', why: 'unreadable' }
      await sleep($, 10 * (attempt + 1))
    }
  }
}

// One writer at a time, mod or CLI: an exclusively created `state.json.lock` holding a token.
async function lock($: EngineInterface, dir: string): Promise<string> {
  const path = `${dir}/state.json.lock`
  const token = `${Date.now()}-${Math.random().toString(36).slice(2)}`
  const started = Date.now()
  for (let attempt = 0; ; attempt++) {
    let refused: unknown = null
    try { if ((await $.fs.write(path, token, { ifVersion: 0 })).isSet) return token } catch (err) { refused = err }
    let held = true
    try {
      if (await stale($, path)) await breakDead($, path, token)
    } catch {
      try { held = await $.fs.exists(path) } catch { /* unknown: treat as held */ }
    }
    // No lock file and the write is still refused: the folder cannot be written. Say that, not "in progress".
    if (!held && refused !== null && Date.now() - started > 1_000) throw refused
    if (Date.now() - started > LOCK_WAIT_MS) throw new Error('another presence change is still in progress')
    await sleep($, 20 + Math.min(attempt, 10) * 10)
  }
}

// Stale in either direction: a clock set back must not make a dead lock immortal.
async function stale($: EngineInterface, file: string): Promise<boolean> {
  return Math.abs(Date.now() - (await $.fs.stat(file)).mtimeMs) > LOCK_STALE_MS
}

// A lock is removed only by its holder or by the one writer holding `state.json.lock.break`, who looks
// again first: a fresh lock that took a dead one's place is never mistaken for it.
async function breakDead($: EngineInterface, path: string, token: string): Promise<void> {
  const breaker = `${path}.break`
  if (!(await $.fs.write(breaker, token, { ifVersion: 0 })).isSet) {
    // shortcut: a breaker that crashed in its few milliseconds is cleared once stale, and two writers clearing
    // the same one could both break; upgrade if two crashes in a row ever race in practice.
    if (await stale($, breaker)) await $.fs.remove(breaker)
    return
  }
  try {
    // A lock that changed hands since the first look is someone's live lock: leave it.
    const dead = await $.fs.read(path)
    if (await stale($, path) && (await $.fs.read(path)) === dead) await $.fs.remove(path)
  } finally { await release($, breaker, token) }
}

function unlock($: EngineInterface, dir: string, token: string): Promise<void> {
  return release($, `${dir}/state.json.lock`, token)
}

async function release($: EngineInterface, path: string, token: string): Promise<void> {
  // Only the holder releases: a file broken as stale and taken again belongs to someone else.
  for (let attempt = 0; attempt < 20; attempt++) {
    try { if ((await $.fs.read(path)) === token) await $.fs.remove(path); return } catch {
      // Gone is done. A remove refused for a moment is tried again, or every writer waits out the stale time.
      try { if (!(await $.fs.exists(path))) return } catch { /* try again */ }
      await sleep($, 10)
    }
  }
}

const LEFT_TO_HOLDER = 'saved, but another change now holds the lock; the present file was left to it'
const TAKEN_OVER = 'another change took over while this one was stalled; nothing was saved'

/** Whether this writer still holds the lock: one that stalled past the stale age may have lost it to another. */
async function holds($: EngineInterface, dir: string, token: string): Promise<boolean> {
  for (let attempt = 0; attempt < 5; attempt++) {
    try { return (await $.fs.read(`${dir}/state.json.lock`)) === token } catch {
      try { if (!(await $.fs.exists(`${dir}/state.json.lock`))) return false } catch { /* try again */ }
      await sleep($, 10 * (attempt + 1))
    }
  }
  return false
}

/** Replaces state.json through a temporary file. Throws only when the replace did not happen. */
async function writeAtomic($: EngineInterface, dir: string, state: State, mine: () => Promise<boolean>): Promise<void> {
  const file = `${dir}/state.json`
  const tmp = `${file}.${Date.now()}-${Math.random().toString(36).slice(2)}.tmp`
  await $.fs.write(tmp, `${JSON.stringify(state)}\n`)
  try {
    if (!(await mine())) throw new Error(TAKEN_OVER)
    for (let attempt = 0; ; attempt++) {
      // On Windows the replace fails while another process has the file open: wait and retry.
      try { await $.fs.rename(tmp, file); break } catch (err) {
        if (attempt >= 30) throw err
        await sleep($, 5 + attempt * 5)
      }
    }
  } catch (err) {
    try { await $.fs.remove(tmp) } catch { /* nothing to clean */ }
    throw err
  }
}

/** `present` exists exactly while the state on disk says available. Only a transition calls this. */
async function setPresent($: EngineInterface, dir: string, here: boolean): Promise<void> {
  const path = `${dir}/present`
  if (here) await $.fs.write(path, '')
  else try { await $.fs.remove(path) } catch { if (await $.fs.exists(path)) throw new Error('could not remove the present file') }
}

/** Other accounts on this machine must not read the note or the session list. `$.fs` sets no modes: `chmod`, macOS and Linux.
 *  Only for the default folder or one AFKSwitch made: a folder the user named keeps the mode they gave it. */
export async function narrow($: EngineInterface, dir: string): Promise<void> {
  try {
    if ((await $.session.info()).platform === 'windows') return
    await $.process.run(['chmod', '700', dir], { cwd: $.plugin.root, timeoutMs: 5000 })
  } catch { /* best effort: PRIVACY.md says how to narrow it by hand */ }
}

async function sweep($: EngineInterface, dir: string): Promise<void> {
  try {
    for (const entry of await $.fs.list(dir)) {
      const leftover = entry.name.startsWith('state.json.') && (entry.name.endsWith('.tmp') || entry.name.includes('.lock.stale-'))
      if (leftover && Date.now() - entry.mtimeMs > ORPHAN_MS) try { await $.fs.remove(`${dir}/${entry.name}`) } catch { /* next time */ }
    }
  } catch { /* housekeeping never fails a transition */ }
}

/**
 * The only way the state changes. Under the lock: read, decide, replace the file through a
 * temporary one, read it back, then make `present` match. A failure leaves the last valid
 * state in place and says why; nothing is ever written straight into state.json.
 */
export async function transition($: EngineInterface, dir: string, command: 'afk' | 'back', note: string | null): Promise<Outcome> {
  const status: Status = command === 'afk' ? 'afk' : 'available'
  const context = status === 'afk' && note ? note : null
  const problem = contextProblem(context)
  if (problem) return { ok: false, error: problem }
  let made = false
  try { made = !(await $.fs.exists(dir)) } catch { /* unknown: treated as the user's own folder */ }
  let token: string
  try { token = await lock($, dir) } catch (err) { return { ok: false, error: message(err) } }
  const mine = (): Promise<boolean> => holds($, dir, token)
  try {
    if (made || !(await $.env.get('AFKSWITCH_STATE_DIR'))) await narrow($, dir)
    const prior = await readState($, dir)
    if (prior.kind === 'unknown' && prior.why === 'future') return { ok: false, error: 'state.json was written by a newer AFKSwitch; update this one' }
    if (prior.kind === 'unknown' && prior.why === 'unreadable') return { ok: false, error: 'state.json could not be read' }
    const previous = prior.kind === 'ok' ? prior.state : null
    const same = previous !== null && previous.status === status
      && (previous.context === context || (status === 'afk' && context === null))   // /afk alone keeps the note
    // A new note while away is a change, not a new absence: `since` stays.
    const state: State = same ? previous : { version: 2, status, since: previous?.status === status ? previous.since : new Date().toISOString(), context, generation: (previous?.generation ?? 0) + 1 }
    let backup: string | null = null
    if (!same) {
      if (prior.kind === 'unknown' && prior.why !== 'empty') {
        backup = `${dir}/state.json.corrupt-${new Date().toISOString().replace(/[-:.]/g, '')}`
        await $.fs.copy(`${dir}/state.json`, backup)
      }
      // Away: `present` goes first, so it never claims the user is here while the state says away.
      if (status === 'afk') {
        if (!(await mine())) throw new Error(TAKEN_OVER)
        await setPresent($, dir, false)
      }
      try { await writeAtomic($, dir, state, mine) } catch (err) {
        // Not replaced: `present` follows what is on disk now, unless a newer holder already made it so.
        try {
          const now = await readState($, dir)
          if (now.kind === 'ok' && await mine()) await setPresent($, dir, now.state.status === 'available')
        } catch { /* the state still stands */ }
        throw err
      }
      // Replaced: saved. A read-back that fails now is a warning; a different state means another writer won.
      const check = await readState($, dir)
      if (check.kind === 'ok' && JSON.stringify(check.state) !== JSON.stringify(state)) {
        if (await mine()) await setPresent($, dir, check.state.status === 'available')
        return { ok: false, error: 'the saved state did not read back as written' }
      }
      if (check.kind !== 'ok') return await finish($, dir, mine, { ok: true, changed: true, state, previous, backup, warning: 'saved, but it could not be read back to check it' })
    }
    return await finish($, dir, mine, { ok: true, changed: !same, state, previous, backup, warning: null })
  } catch (err) {
    return { ok: false, error: message(err) }
  } finally {
    await unlock($, dir, token)
  }
}

/** After the state is saved: make `present` match it. A failure here is a warning, never "not saved". */
async function finish($: EngineInterface, dir: string, mine: () => Promise<boolean>, out: Outcome & { ok: true }): Promise<Outcome> {
  try {
    // A writer that lost the lock after saving leaves `present` to the one that took over.
    if (await mine()) await setPresent($, dir, out.state.status === 'available')
    else out.warning ??= LEFT_TO_HOLDER
  } catch (err) {
    out.warning = `saved, but the present file could not be updated: ${message(err)}`
  }
  await sweep($, dir)
  return out
}
