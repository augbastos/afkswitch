// The state transaction of the mod (plugin/hooks/presence.ts) against real files, on every
// OS in CI: integrity, the lock, generation, and the `present` file. Run: node --test test/
import assert from 'node:assert/strict'
import { execFile, spawnSync } from 'node:child_process'
import * as fs from 'node:fs'
import * as os from 'node:os'
import * as path from 'node:path'
import { after, test } from 'node:test'
import { promisify } from 'node:util'
import { parseState, readState, stateDir, transition } from '../plugin/hooks/presence.ts'
import { host } from './host.ts'

const here = import.meta.dirname
const made: string[] = []
const fresh = (): string => { made.push(fs.mkdtempSync(path.join(os.tmpdir(), 'afkswitch-'))); return made.at(-1) as string }
after(() => { for (const dir of made) fs.rmSync(dir, { recursive: true, force: true }) })
const disk = (dir: string): any => JSON.parse(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'))
const present = (dir: string): boolean => fs.existsSync(path.join(dir, 'present'))
const leftovers = (dir: string): string[] => fs.readdirSync(dir).filter(n => n.endsWith('.tmp') || n.includes('.lock'))

test('afk then back: generation counts durable changes and present follows the state', async () => {
  const dir = fresh(), $ = host({})
  const away = await transition($, dir, 'afk', 'lunch')
  assert.ok(away.ok && away.changed && away.state.generation === 1 && away.state.context === 'lunch')
  assert.equal(present(dir), false)
  const back = await transition($, dir, 'back', null)
  assert.ok(back.ok && back.changed && back.state.generation === 2 && back.state.context === null)
  assert.equal(back.ok && back.previous?.status, 'afk')
  assert.equal(present(dir), true)
  assert.deepEqual(leftovers(dir), [])
})

test('a repeat changes nothing; a new note is a new generation', async () => {
  const dir = fresh(), $ = host({})
  const first = await transition($, dir, 'afk', 'a')
  const again = await transition($, dir, 'afk', 'a')
  assert.ok(first.ok && again.ok && !again.changed)
  assert.deepEqual(again.ok && again.state, first.ok && first.state)
  const other = await transition($, dir, 'afk', 'b')
  assert.ok(other.ok && other.changed && other.state.generation === 2)
  // A repeat also repairs a `present` file something else left behind.
  fs.writeFileSync(path.join(dir, 'present'), '')
  await transition($, dir, 'afk', 'b')
  assert.equal(present(dir), false)
})

test('the state file is only ever replaced, never written in place', async () => {
  const dir = fresh(), writes: string[] = []
  const $ = host({}, {}, writes)
  await transition($, dir, 'afk', null)
  await transition($, dir, 'back', null)
  assert.ok(writes.length > 0 && !writes.includes('state.json'), writes.join())
})

test('a failed replace keeps the last valid state, cleans up, and puts present back', async () => {
  const dir = fresh()
  await transition(host({}), dir, 'back', null)
  const before = fs.readFileSync(path.join(dir, 'state.json'), 'utf8')
  const broken = host({}, { rename: (_from, to) => { if (to.endsWith('state.json')) throw Object.assign(new Error('EPERM'), { code: 'EPERM' }) } })
  const out = await transition(broken, dir, 'afk', null)
  assert.equal(out.ok, false)
  assert.equal(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'), before)
  assert.equal(present(dir), true)
  assert.deepEqual(leftovers(dir), [])
})

test('a replace refused a few times is retried', async () => {
  const dir = fresh()
  let refusals = 3
  const flaky = host({}, { rename: (_from, to) => { if (to.endsWith('state.json') && refusals-- > 0) throw Object.assign(new Error('EPERM'), { code: 'EPERM' }) } })
  const out = await transition(flaky, dir, 'afk', null)
  assert.ok(out.ok && disk(dir).status === 'afk')
})

test('a new note while away keeps when the absence began', async () => {
  const dir = fresh()
  const first = await transition(host({}), dir, 'afk', 'lunch')
  await new Promise(done => setTimeout(done, 5))
  const second = await transition(host({}), dir, 'afk', 'longer lunch')
  assert.ok(first.ok && second.ok && second.changed)
  assert.equal(second.state.since, first.state.since)
  assert.equal(second.state.generation, 2)
  const third = await transition(host({}), dir, 'afk', null)
  assert.ok(third.ok && !third.changed)
  assert.equal(third.state.context, 'longer lunch')
})

test('empty, broken and invalid files are unknown; a transition backs up what it replaces', async () => {
  const $ = host({})
  for (const [raw, why, kept] of [['', 'empty', false], ['{nope', 'malformed', true], ['{"version":1,"status":"afk","since":"2026-01-01T00:00:00Z","context":null}', 'invalid', true]] as const) {
    const dir = fresh()
    fs.writeFileSync(path.join(dir, 'state.json'), raw)
    assert.deepEqual(await readState($, dir), { kind: 'unknown', why })
    const out = await transition($, dir, 'afk', null)
    assert.ok(out.ok && out.state.generation === 1)
    assert.equal(out.ok && out.backup !== null, kept)
    if (out.ok && out.backup) assert.equal(fs.readFileSync(out.backup, 'utf8'), raw)
  }
})

test('a file from a newer version is refused and left alone', async () => {
  const dir = fresh(), raw = '{"version":3,"status":"afk"}'
  fs.writeFileSync(path.join(dir, 'state.json'), raw)
  const out = await transition(host({}), dir, 'back', null)
  assert.equal(out.ok, false)
  assert.equal(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'), raw)
  assert.equal(present(dir), false)
})

test('a note with a control character or over the limit is refused before anything is touched', async () => {
  const dir = fresh(), $ = host({})
  assert.equal((await transition($, dir, 'afk', 'a\u001bb')).ok, false)
  assert.equal((await transition($, dir, 'afk', 'x'.repeat(2049))).ok, false)
  assert.deepEqual(fs.readdirSync(dir), [])
})

test('a dead lock is broken, in the past or in the future; a live one is waited for', async () => {
  for (const shift of [-60_000, 60_000]) {
    const dir = fresh(), lock = path.join(dir, 'state.json.lock')
    fs.writeFileSync(lock, 'someone else')
    const when = new Date(Date.now() + shift)
    fs.utimesSync(lock, when, when)
    assert.equal((await transition(host({}), dir, 'afk', null)).ok, true)
    assert.deepEqual(leftovers(dir), [])
  }
  const dir = fresh(), lock = path.join(dir, 'state.json.lock')
  fs.writeFileSync(lock, 'someone else')
  setTimeout(() => fs.unlinkSync(lock), 200)
  assert.equal((await transition(host({}), dir, 'afk', null)).ok, true)
})

test('a lock that took a dead one\'s place while this writer looked is not broken', async () => {
  const dir = fresh(), lock = path.join(dir, 'state.json.lock')
  fs.writeFileSync(lock, 'dead')
  const long = new Date(Date.now() - 60_000)
  fs.utimesSync(lock, long, long)
  let held = ''
  const $ = host({}, {
    write: file => {
      // This writer judged the lock dead. Before it takes the breaker, a second one breaks it and a third locks.
      if (path.basename(file) !== 'state.json.lock.break' || held !== '') return
      fs.unlinkSync(lock)
      fs.writeFileSync(lock, 'live')
      held = 'taken'
      setTimeout(() => { held = fs.existsSync(lock) ? fs.readFileSync(lock, 'utf8') : 'broken'; fs.rmSync(lock, { force: true }) }, 150)
    },
  })
  assert.equal((await transition($, dir, 'afk', null)).ok, true)
  assert.equal(held, 'live')
  assert.deepEqual(leftovers(dir), [])
})
test('a breaker left by a crash is cleared once stale, and the dead lock is broken', async () => {
  const dir = fresh(), long = new Date(Date.now() - 60_000)
  for (const name of ['state.json.lock', 'state.json.lock.break']) {
    fs.writeFileSync(path.join(dir, name), 'dead')
    fs.utimesSync(path.join(dir, name), long, long)
  }
  assert.equal((await transition(host({}), dir, 'afk', null)).ok, true)
  assert.deepEqual(leftovers(dir), [])
})
test('the state folder is narrowed to its owner on macOS and Linux', { skip: process.platform === 'win32' }, async () => {
  const dir = path.join(fresh(), 'state')
  fs.mkdirSync(dir, { mode: 0o755 })
  fs.chmodSync(dir, 0o755)
  assert.equal((await transition(host({}), dir, 'afk', 'private note')).ok, true)
  assert.equal(fs.statSync(dir).mode & 0o777, 0o700)
})
test('the mod judges every shared state file the same way as the Python CLI', () => {
  const cases = JSON.parse(fs.readFileSync(path.join(here, 'state.cases.json'), 'utf8'))
  assert.ok(cases.length > 40)
  for (const c of cases) {
    const raw = c.hex ? Buffer.from(c.hex, 'hex').toString('utf8') : c.raw
    const read = parseState(raw)
    assert.equal(read.kind === 'ok' ? 'ok' : (read as { why: string }).why, c.kind, JSON.stringify(c))
  }
})

test('a state that was replaced but could not be read back: present follows the disk', async () => {
  const dir = fresh()
  await transition(host({}), dir, 'back', null)
  let replaced = false
  const $ = host({}, {
    rename: (_from, to) => { if (to.endsWith('state.json')) replaced = true },
    read: file => { if (replaced && file.endsWith('state.json')) throw Object.assign(new Error('EBUSY'), { code: 'EBUSY' }) },
  })
  const out = await transition($, dir, 'afk', null)
  // Replaced is saved: the failed read-back is a warning, not "not switched".
  assert.ok(out.ok && /could not be read back/.test(out.warning ?? ''), JSON.stringify(out))
  assert.equal(disk(dir).status, 'afk')
  assert.equal(present(dir), false)
})

test('a failure after the state is saved is a warning, not a failure', async () => {
  const dir = fresh()
  await transition(host({}), dir, 'afk', null)
  const full = host({}, { write: file => { if (path.basename(file) === 'present') throw Object.assign(new Error('ENOSPC'), { code: 'ENOSPC' }) } })
  const out = await transition(full, dir, 'back', null)
  assert.ok(out.ok && out.changed && /present file could not be updated/.test(out.warning ?? ''), JSON.stringify(out))
  assert.equal(disk(dir).status, 'available')
  const again = await transition(host({}), dir, 'afk', null)
  assert.ok(again.ok && again.warning === null)
})

test('a writer that lost the lock while stalled saves nothing and leaves present alone', async () => {
  for (const command of ['afk', 'back'] as const) {
    const dir = fresh(), lock = path.join(dir, 'state.json.lock')
    await transition(host({}), dir, command === 'afk' ? 'back' : 'afk', null)
    const before = fs.readFileSync(path.join(dir, 'state.json'), 'utf8'), had = present(dir)
    let first = true
    const $ = host({}, {
      // It stalled past the stale age right after reading: another writer broke the lock and holds it now.
      read: file => { if (first && file.endsWith('state.json')) { first = false; fs.writeFileSync(lock, 'newer holder') } },
    })
    const out = await transition($, dir, command, null)
    assert.ok(!out.ok && /took over/.test(out.error), JSON.stringify(out))
    assert.equal(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'), before)
    assert.equal(present(dir), had)
    assert.equal(fs.readFileSync(lock, 'utf8'), 'newer holder')  // not ours to remove
  }
})

test('a writer that loses the lock later on leaves the state and present to the new holder', async () => {
  {  // Away, the lock lost after present went: the replace is refused and present is not put back.
    const dir = fresh(), lock = path.join(dir, 'state.json.lock')
    await transition(host({}), dir, 'back', null)
    const before = fs.readFileSync(path.join(dir, 'state.json'), 'utf8')
    const $ = host({}, { write: file => { if (file.endsWith('.tmp')) fs.writeFileSync(lock, 'newer holder') } })
    const out = await transition($, dir, 'afk', null)
    assert.ok(!out.ok && /took over/.test(out.error), JSON.stringify(out))
    assert.equal(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'), before)
    assert.equal(present(dir), false)  // removed while it held the lock; the new holder sets it
    assert.equal(fs.readFileSync(lock, 'utf8'), 'newer holder')
  }
  {  // Back, the lock lost right at the replace: saved, and present is left to the new holder, with a warning.
    const dir = fresh(), lock = path.join(dir, 'state.json.lock')
    await transition(host({}), dir, 'afk', null)
    const $ = host({}, { rename: (from, to) => { if (to.endsWith('state.json')) fs.writeFileSync(lock, 'newer holder') } })
    const out = await transition($, dir, 'back', null)
    assert.ok(out.ok && /holds the lock/.test(out.warning ?? ''), JSON.stringify(out))
    assert.equal(JSON.parse(fs.readFileSync(path.join(dir, 'state.json'), 'utf8')).status, 'available')
    assert.equal(present(dir), false)
    assert.equal(fs.readFileSync(lock, 'utf8'), 'newer holder')
  }
})

test('a state another writer replaced before the read-back is a failure, and present follows the disk', async () => {
  const dir = fresh(), file = path.join(dir, 'state.json')
  await transition(host({}), dir, 'back', null)
  const theirs = JSON.stringify({ version: 2, status: 'available', since: new Date().toISOString(), context: null, generation: 9 })
  let reads = 0
  // The first read of state.json is the state before; the second is the read-back after the replace.
  const $ = host({}, { read: f => { if (f.endsWith('state.json') && ++reads === 2) fs.writeFileSync(file, theirs) } })
  const out = await transition($, dir, 'afk', 'note')
  assert.ok(!out.ok && /did not read back/.test(out.error), JSON.stringify(out))
  assert.equal(fs.readFileSync(file, 'utf8'), theirs)
  assert.equal(present(dir), true)
})

test('a folder named in AFKSWITCH_STATE_DIR keeps its mode; one AFKSwitch makes is narrowed', { skip: process.platform === 'win32' }, async () => {
  const mine = path.join(fresh(), 'state')
  fs.mkdirSync(mine, { mode: 0o755 })
  fs.chmodSync(mine, 0o755)
  assert.equal((await transition(host({ AFKSWITCH_STATE_DIR: mine }), mine, 'afk', 'private note')).ok, true)
  assert.equal(fs.statSync(mine).mode & 0o777, 0o755)
  const made = path.join(fresh(), 'new-state')
  assert.equal((await transition(host({ AFKSWITCH_STATE_DIR: made }), made, 'afk', 'private note')).ok, true)
  assert.equal(fs.statSync(made).mode & 0o777, 0o700)
})

test('temporary files older than an hour are swept', async () => {
  const dir = fresh(), old = path.join(dir, 'state.json.123-abc.tmp'), recent = path.join(dir, 'state.json.456-def.tmp')
  fs.writeFileSync(old, '')
  fs.writeFileSync(recent, '')
  const then = new Date(Date.now() - 2 * 3_600_000)
  fs.utimesSync(old, then, then)
  await transition(host({}), dir, 'afk', null)
  assert.equal(fs.existsSync(old), false)
  assert.equal(fs.existsSync(recent), true)
})

test('the state folder rule matches the shared cases, the same ones the Python CLI is tested with', async () => {
  const cases = JSON.parse(fs.readFileSync(path.join(here, 'statedir.cases.json'), 'utf8'))
  assert.ok(cases.length > 0)
  for (const c of cases) assert.equal(((await stateDir(host(c.env))) ?? '').replace(/\\/g, '/'), c.expect, JSON.stringify(c.env))
  assert.equal(await stateDir(host({})), null)
})

test('concurrent writers, mod and Python CLI: no lost update, no invalid file, present matches', async () => {
  const dir = fresh(), run = promisify(execFile)
  const python = [process.env.PYTHON, 'python3', 'python'].find(p => p && spawnSync(p, ['--version']).status === 0)
  let invalid = 0, reading = true, seen = false
  const reader = (async () => {
    while (reading) {
      const read = await readState(host({}), dir)
      // Once the file exists it never goes missing: a reader that saw "missing" would announce "back".
      if (read.kind === 'ok') seen = true
      else if (read.kind === 'unknown' || seen) invalid++
      await new Promise(done => setTimeout(done, 1))
    }
  })()
  const mods = [0, 1, 2, 3].map(seed => run(process.execPath, ['--experimental-strip-types', '--no-warnings', path.join(here, 'state.worker.ts'), dir, '15', String(seed)]))
  const clis = !python ? [] : [0, 1, 2].map(async seed => {
    let changed = 0, failed = 0
    for (let i = 0; i < 10; i++) {
      const out = await run(python, [path.join(here, '..', 'cli', 'afkswitch.py'), (i + seed) % 2 ? 'afk' : 'back'], { env: { ...process.env, AFKSWITCH_STATE_DIR: dir } }).catch(err => err)
      const line = JSON.parse(String(out.stdout).trim())
      if (!line.ok) failed++
      else if (line.changed) changed++
    }
    return { stdout: JSON.stringify({ changed, failed }) }
  })
  const totals = (await Promise.all([...mods, ...clis])).map(r => JSON.parse(String(r.stdout).trim()))
  reading = false
  await reader
  assert.ok(python || !process.env.CI, 'CI must run the CLI writers: no Python was found')
  if (!python) console.log('python not found: the CLI writers were skipped')
  assert.equal(totals.reduce((n, t) => n + t.failed, 0), 0, 'a transition failed')
  assert.equal(invalid, 0, 'a reader saw an invalid state file')
  const final = parseState(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'))
  assert.ok(final.kind === 'ok')
  // Every durable change took the lock, so the counter equals the number of changes.
  assert.equal(final.kind === 'ok' && final.state.generation, totals.reduce((n, t) => n + t.changed, 0))
  assert.equal(present(dir), final.kind === 'ok' && final.state.status === 'available')
  assert.deepEqual(leftovers(dir), [])
})
