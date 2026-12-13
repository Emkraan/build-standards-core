// Date: 2026-12-11
// Purpose: a page that moved onto the ds layer draws its surfaces with the ds parts, never the card parts of the kit, and a table
// on it falls to cards on a phone. Each batch of migrated pages adds its names to MIGRATED.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const MIGRATED = ['Alerts', 'NeedsMe', 'Links', 'links/LinkHealth', 'TeamHub', 'TeamPerformance', 'TeamHistory', 'MemberReviews', 'YearlyReview', 'Search', 'Backlog']

test('a migrated page imports its surfaces from the ds layer and no longer uses Card or CardHead', () => {
  for (const page of MIGRATED) {
    const src = read(`../src/pages/${page}.tsx`)
    assert.match(src, /from '(?:\.\.\/)+components\/ds['\/]/, page)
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

test('a hub page header is the ds PageHeader, which takes its title and chip from the rail and so is given no title', () => {
  for (const page of ['Links', 'TeamHub', 'Search']) {
    const src = read(`../src/pages/${page}.tsx`)
    assert.match(src, /<PageHeader\b/, page)
    assert.doesNotMatch(src, /<HubHeader\b/, page)
    assert.doesNotMatch(src, /<PageHeader[^>]*\btitle=/, page)
  }
})

test('the Team tabs are keyed items, the index tab is the empty key, and the yearly count is a tab count', () => {
  const src = read('../src/pages/TeamHub.tsx')
  assert.match(src, /indexKey=""/)
  for (const k of ["key: ''", "key: 'members'", "key: 'yearly'", "key: 'history'"]) assert.ok(src.includes(k), k)
  assert.match(src, /count: yr \? notFinal : undefined/)
})

test('Link health is a Section over a Panel that takes the danger tone while a link is dead', () => {
  const src = read('../src/pages/links/LinkHealth.tsx')
  assert.match(src, /<Section\b[\s\S]*countTone="danger"/)
  assert.match(src, /<Panel tone=\{open \? 'danger' : undefined\}>/)
})

test('the Team pages draw a stat row as StatTile children, a section as Section over Panel, and an empty page as the page empty state', () => {
  for (const page of ['TeamPerformance', 'MemberReviews', 'YearlyReview']) {
    const src = read(`../src/pages/${page}.tsx`)
    assert.match(src, /<StatRow>\s*<StatTile\b/, page)
    assert.match(src, /<Section\b/, page)
    assert.match(src, /<Panel\b/, page)
    assert.doesNotMatch(src, /components\/StatRow'/, page)
  }
  assert.match(read('../src/pages/MemberReviews.tsx'), /<EmptyState page title=/)
  assert.match(read('../src/pages/YearlyReview.tsx'), /<EmptyState page title=/)
})

test('the strengths, watch and blocked lists of a review take a state tone and not a hue name', () => {
  for (const page of ['TeamPerformance', 'MemberReviews']) {
    const src = read(`../src/pages/${page}.tsx`)
    assert.doesNotMatch(src, /hue=\"(green|amber|blue|teal|red)\"/, page)
    assert.match(src, /tone=\"success\"/, page)
    assert.match(src, /tone=\"warning\"/, page)
  }
})

test('a member year is an interactive Panel that navigates, so the whole tile is the control', () => {
  const src = read('../src/pages/MemberReviews.tsx')
  assert.match(src, /<Panel key=\{y\} as="button" interactive\b/)
  assert.match(src, /navigate\(`\/team\/yearly\?year=/)
})

test('Search shows one Section over a Panel per source and the page empty state before a query', () => {
  const src = read('../src/pages/Search.tsx')
  assert.match(src, /<Section key=\{g\.kind\}/)
  assert.match(src, /<EmptyState page icon=\{<IconSearch \/>\} title="Type at least two characters\."/)
})

test('Backlog is a stat row of tiles with a high count in the danger tone, and one Section over a Panel', () => {
  const src = read('../src/pages/Backlog.tsx')
  assert.match(src, /<StatTile value=\{highCount\} label="High and highest" tone=\{highCount > 0 \? 'danger' : undefined\}/)
  assert.match(src, /<Section\s+title="My backlog"/)
  assert.doesNotMatch(src, /components\/StatRow'/)
})
