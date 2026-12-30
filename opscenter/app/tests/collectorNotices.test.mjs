// The collector notices: the server's verdicts become notices, and with no schedule configured (no verdict) nothing shows.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { collectorNotices } from '../src/lib/collectorNotices.ts'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const NOW = Date.parse('2026-11-16T15:00:00Z')
const OLD = '2026-11-16T12:00:00Z'

test('no schedule, no data and healthy sources show nothing', () => {
  assert.deepEqual(collectorNotices(undefined, null, NOW), [])
  assert.deepEqual(collectorNotices([{ name: 'Mail', updated: OLD }], { generated_utc: OLD }, NOW), [])
  assert.deepEqual(collectorNotices([{ name: 'Mail', updated: OLD, lapsed: false }], { synth_stale: false }, NOW), [])
})

test('a lapsed source is named with its age, and one never read says so', () => {
  const got = collectorNotices([{ name: 'Mail', updated: OLD, lapsed: true }, { name: 'Chat', updated: null, lapsed: true }], null, NOW)
  assert.deepEqual(got.map((n) => n.title), ['Mail was last read 3 hours ago', 'Chat has no reading'])
  assert.match(got[0].detail, /The last read was /)
  assert.doesNotMatch(got[1].detail, /The last read was /)
})

test('a stale analysis comes first', () => {
  const got = collectorNotices([{ name: 'Mail', updated: OLD, lapsed: true }], { generated_utc: OLD, synth_stale: true }, NOW)
  assert.deepEqual(got.map((n) => n.key), ['analysis', 'monitor-Mail'])
  assert.equal(got[0].title, 'The Action Center analysis last ran 3 hours ago')
})

test('the notice sits in the tray of every page and applies no age rule of its own', () => {
  assert.match(read('../src/App.tsx'), /aria-label="Notices">[\s\S]*?<CollectorNotice \/>[\s\S]*?<\/section>/)
  assert.doesNotMatch(read('../src/components/CollectorNotice.tsx'), /Date\.now|60_000/)
})
