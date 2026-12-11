// Date: 2026-12-11
// Purpose: the ds layer (opscenter/DESIGN.md 12.130): the hub key of a path, the accent table that covers every hub key, and the
// binding files that keep the drawing in the kit. The pieces are checked as source and as the pure function they are built on.
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { test } from 'node:test'
import { HUB_KEYS, hubKeyOf } from '../src/lib/hubKey.ts'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const DS = new URL('../src/components/ds/', import.meta.url)

test('a path takes the key of the rail entry that owns it, Search takes its own, anything else has none', () => {
  assert.equal(hubKeyOf('/action/completed', '/action'), 'action')
  assert.equal(hubKeyOf('/work/backlog', '/work'), 'work')
  assert.equal(hubKeyOf('/platform', '/platform'), 'platform')
  assert.equal(hubKeyOf('/search', undefined), 'search')
  assert.equal(hubKeyOf('/search/anything', undefined), 'search')
  // null state: no rail entry owns the path (an extension page, an unknown path), so no accent is set and the app accent stays
  assert.equal(hubKeyOf('/ext/thing', '/ext/thing'), '')
  assert.equal(hubKeyOf('/nowhere', undefined), '')
})

test('every hub key has a colour in ds.css and no hub is a pure state hue', () => {
  const css = read('../src/components/ds/ds.css')
  for (const key of [...new Set([...Object.values(HUB_KEYS), 'search'])]) assert.match(css, new RegExp(`\\[data-hub='${key}'\\]`), key)
  for (const state of ['hue-red', 'hue-amber', 'hue-green']) assert.doesNotMatch(css.replace(/color-mix\([^;]*;/g, ''), new RegExp(`--hub: rgb\\(var\\(--${state}\\)\\)`), state)
})

test('the ds styles do not redraw what the kit draws and do not claim the shell stat row classes', () => {
  const css = read('../src/components/ds/ds.css')
  assert.doesNotMatch(css, /\.ds-|\.hp-/, 'ds.css holds the accent table only')
  for (const f of readdirSync(DS)) {
    if (!f.endsWith('.tsx')) continue
    assert.doesNotMatch(read(`../src/components/ds/${f}`), /className="ds-/, `${f} draws no ds- class, the kit hp- parts do the drawing`)
  }
})

test('the header is the kit header fed from the rail, and a path no hub owns fails loudly', () => {
  const src = read('../src/components/ds/PageHeader.tsx')
  assert.match(src, /<HubPageHeader hub=\{hub\.key\} icon=\{hub\.icon\} title=\{hub\.label\}/)
  assert.match(src, /which no hub owns/)
})

test('the page root carries the hub key of the open path', () => {
  assert.match(read('../src/App.tsx'), /<div className="oc-page" data-hub=\{hubKeyFor\(pathname\) \|\| undefined\}>/)
  assert.match(read('../src/App.tsx'), /import '\.\/components\/ds\/ds\.css'/)
})

test('the ds index exports every part a page is built from', () => {
  const src = read('../src/components/ds/index.ts')
  for (const name of ['EmptyState', 'FilterMenu', 'PageHeader', 'TabIntro', 'Panel', 'Row', 'RouteTabs', 'Section', 'Segmented', 'RouteSegmented', 'StatRow', 'StatTile', 'StatusPill', 'HubTabs', 'hubForPath', 'hubKeyFor'])
    assert.ok(new RegExp(`\\b${name}\\b`).test(src), name)
})
