// Spend page: Team seat numbering and the billed against estimated Enterprise figure (pages/infra/data.ts, Spend.tsx).
// data.ts pulls in react, so the two seat functions are cut out of the source and loaded on their own.
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

const dataSrc = readFileSync(new URL('../src/pages/infra/data.ts', import.meta.url), 'utf8')
const spendSrc = readFileSync(new URL('../src/pages/infra/Spend.tsx', import.meta.url), 'utf8')
const cut = (name) => {
  const start = dataSrc.indexOf(`export function ${name}(`)
  assert.ok(start >= 0, name)
  return dataSrc.slice(start, dataSrc.indexOf('\n}\n', start) + 3)
}
const dir = mkdtempSync(join(tmpdir(), 'spend-seats-'))
const file = join(dir, 'seats.ts')
writeFileSync(file, `type LlmAccount = any\n${cut('teamSeats')}\n${cut('servingTeam')}`)
const { teamSeats, servingTeam } = await import(file)

const acct = (id, kind, priority, over = {}) => ({ cred_id: id, kind, priority, routing: false, cooling_down: false, ...over })

test('team seats come in pool order and never include the enterprise account', () => {
  const list = [acct('e', 'claude_enterprise', 9), acct('t2', 'claude_team', 2), acct('t1', 'claude_team', 1)]
  assert.deepEqual(teamSeats(list).map((a) => a.cred_id), ['t1', 't2'])
  assert.deepEqual(teamSeats(undefined), [])
})

test('the serving seat is the routing one, else the first with room, else the first', () => {
  const t1 = acct('t1', 'claude_team', 1, { cooling_down: true })
  const t2 = acct('t2', 'claude_team', 2)
  const t3 = acct('t3', 'claude_team', 3, { routing: true })
  assert.equal(servingTeam([t1, t2, t3]).cred_id, 't3')
  assert.equal(servingTeam([t1, t2]).cred_id, 't2')
  assert.equal(servingTeam([t1]).cred_id, 't1')
  assert.equal(servingTeam([]), undefined)
})

test('a seat number shows only when there is more than one seat', () => {
  assert.match(spendSrc, /seats\.length > 1 && n >= 0 \? ` \$\{n \+ 1\}` : ''/)
  assert.match(spendSrc, /const tn = seats\.length > 1 && team \? ` \$\{seats\.indexOf\(team\) \+ 1\}` : ''/)
})

test('an estimate is labelled and never used as the billed base of the projection or the outside figure', () => {
  assert.match(dataSrc, /const billed = ent\?\.spend && !ent\.spend\.estimate \? ent\.spend : null/)
  assert.match(dataSrc, /real: !!billed/)
  assert.match(spendSrc, /const billedSpend = ent\?\.spend && !ent\.spend\.estimate \? ent\.spend : null/)
  assert.match(spendSrc, /\(Hermes estimate\)/)
})
