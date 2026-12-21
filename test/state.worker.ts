// One concurrent writer: alternates afk and back, prints how many transitions changed the state.
import { transition } from '../plugin/hooks/presence.ts'
import { host } from './host.ts'

const [dir, rounds, seed] = process.argv.slice(2)
const $ = host({})
let changed = 0
let failed = 0
for (let i = 0; i < Number(rounds); i++) {
  const out = await transition($, dir!, (i + Number(seed)) % 2 ? 'afk' : 'back', null)
  if (!out.ok) failed++
  else if (out.changed) changed++
}
console.log(JSON.stringify({ changed, failed }))
