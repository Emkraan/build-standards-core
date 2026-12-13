// Table filter logic (src/lib/tableFilters.ts): OR inside a facet, AND across facets, own-facet counts, chips, URL round trip.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import * as m from '../src/lib/tableFilters.ts'

const rows = [
  { id: 'A', sev: 'high', goal: ['x'], hint: true },
  { id: 'B', sev: 'high', goal: ['y'], hint: false },
  { id: 'C', sev: 'low', goal: ['x', 'y'], hint: true },
  { id: 'D', sev: 'low', goal: [], hint: false },
]
const facets = [
  { key: 'sev', label: 'Severity', values: (r) => [r.sev], order: ['high', 'low'] },
  { key: 'goal', label: 'Goal', values: (r) => r.goal },
]
const chips = [{ key: 'hint', label: 'Has hint', test: (r) => r.hint }]
const text = (r) => r.id
const st = (o = {}) => ({ ...m.EMPTY_FILTER, ...o })
const ids = (a) => a.map((r) => r.id).join('')

test('OR inside a facet, AND across facets', () => {
  assert.equal(ids(m.applyFilters(rows, st({ facets: { goal: ['x', 'y'] } }), facets, chips, text)), 'ABC')
  assert.equal(ids(m.applyFilters(rows, st({ facets: { goal: ['x', 'y'], sev: ['low'] } }), facets, chips, text)), 'C')
})

test('search words are ANDed and case blind', () => {
  assert.equal(ids(m.applyFilters(rows, st({ q: 'a' }), facets, chips, text)), 'A')
  assert.equal(ids(m.applyFilters(rows, st({ q: 'a b' }), facets, chips, text)), '')
})

test('facet counts ignore that facet own selection but obey the others', () => {
  const s = st({ facets: { sev: ['high'], goal: ['x'] } })
  const sev = m.facetOptions(rows, s, facets, chips, text, facets[0])
  assert.deepEqual(sev, [
    { value: 'high', count: 1 },
    { value: 'low', count: 1 },
  ])
  const goal = m.facetOptions(rows, s, facets, chips, text, facets[1])
  assert.deepEqual(goal, [
    { value: 'x', count: 1 },
    { value: 'y', count: 1 },
  ])
})

test('a selected value nothing has keeps a zero row so it can be unticked', () => {
  const opts = m.facetOptions(rows, st({ facets: { sev: ['critical'] } }), facets, chips, text, facets[0])
  assert.ok(opts.some((o) => o.value === 'critical' && o.count === 0))
})

test('chip count shows what the chip would leave', () => {
  assert.equal(m.chipCount(rows, st({ facets: { sev: ['low'] } }), facets, chips, text, chips[0]), 1)
  assert.equal(ids(m.applyFilters(rows, st({ chips: ['hint'] }), facets, chips, text)), 'AC')
})

test('URL round trip keeps other parameters and drops empties', () => {
  const s = st({ q: 'z', facets: { sev: ['high', 'low'] }, chips: ['hint'] })
  const p = m.writeFilter(new URLSearchParams('tab=x'), s, facets)
  assert.equal(p.get('tab'), 'x')
  assert.deepEqual(m.parseFilter(p, facets, chips), { q: 'z', facets: { sev: ['high', 'low'] }, chips: ['hint'] })
  const cleared = m.writeFilter(p, m.EMPTY_FILTER, facets)
  assert.equal(cleared.toString(), 'tab=x')
  assert.deepEqual(m.parseFilter(new URLSearchParams('only=nope'), facets, chips).chips, [])
})

test('the run ledger uses the shared bar, caps to the newest rows and lifts the cap while a filter is on', () => {
  const src = readFileSync(new URL('../src/pages/TeamHistory.tsx', import.meta.url), 'utf8')
  assert.match(src, /<FilterBar tf=\{tf\} \/>/)
  assert.match(src, /const LATEST_ROWS = 20/)
  assert.match(src, /capped = !showAll && !filtering && tf\.filtered\.length > LATEST_ROWS/)
  assert.match(src, /\.sort\(\(a, b\) => b\.period\.localeCompare\(a\.period\)\)/)
})
