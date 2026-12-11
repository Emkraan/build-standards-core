// Date: 2026-12-11
// Purpose: a page that moved onto the ds layer draws its surfaces with the ds parts, never the card parts of the kit, and a table
// on it falls to cards on a phone. Each batch of migrated pages adds its names to MIGRATED.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const MIGRATED = ['Alerts', 'NeedsMe', 'ActionRouting']

test('a migrated page imports its surfaces from the ds layer and no longer uses Card or CardHead', () => {
  for (const page of MIGRATED) {
    const src = read(`../src/pages/${page}.tsx`)
    assert.match(src, /from '\.\.\/components\/ds['\/]/, page)
    const kitImport = src.match(/import \{([^}]*)\} from '@kit'/g)?.join(' ') ?? ''
    assert.doesNotMatch(kitImport, /\b(Card|CardHead|EmptyState)\b/, `${page}: a kit card or empty state`)
    assert.doesNotMatch(src, /<Card\b|<CardHead\b/, page)
  }
})

test('a migrated page with a table sets the phone layout of every table to cards', () => {
  for (const page of MIGRATED) {
    const src = read(`../src/pages/${page}.tsx`)
    const tables = src.match(/<Table\b/g)?.length ?? 0
    const cards = src.match(/mobile="cards"/g)?.length ?? 0
    assert.equal(cards, tables, `${page}: ${tables} tables, ${cards} with mobile cards`)
  }
})

test('the Alerts page marks a state with a status word, so its colour comes from the one table', () => {
  const src = read('../src/pages/Alerts.tsx')
  assert.match(src, /<StatusPill status=\{tag\.status\}/)
  for (const w of ['failing', 'needs me', 'active']) assert.ok(src.includes(`'${w}'`), w)
})

test('the stat tiles of a migrated page are children of the one StatRow, and a nonzero state is tinted', () => {
  for (const page of ['Alerts', 'NeedsMe']) {
    const src = read(`../src/pages/${page}.tsx`)
    assert.match(src, /import \{ StatRow, StatTile \} from '\.\.\/components\/ds\/StatTile'/, page)
    assert.match(src, /tone=\{[^}]+\? '(warning|danger)' : undefined\}/, page)
  }
})
