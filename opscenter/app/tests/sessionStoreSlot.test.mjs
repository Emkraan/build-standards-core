// Date: 2026-12-30
// The session database page decisions: the slot is off on a 404, an unread list of running work is never "nothing", an unreadable
// status is never ok, and the page asks before the one write, which always carries the confirm.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import * as m from '../src/lib/sessionStoreSlot.ts'

const GIB = 1024 ** 3

test('the slot is off only when marked off, unknown until answered', () => {
  assert.equal(m.sessionStoreSlot(null), 'unknown')
  assert.equal(m.sessionStoreSlot(m.SESSION_STORE_OFF), 'off')
  assert.equal(m.sessionStoreSlot({ can_compact: false }), 'on')
})

test('sizes and durations read in plain units and an absent value is unknown', () => {
  assert.equal(m.fmtBytes(null), 'unknown')
  assert.equal(m.fmtBytes(2.5 * GIB), '2.5 GiB')
  assert.equal(m.fmtBytes(5 * 1024 ** 2), '5 MiB')
  assert.equal(m.fmtDuration(undefined), 'not measured yet')
  assert.equal(m.fmtDuration(45), '45 seconds')
  assert.equal(m.fmtDuration(600), 'about 10 minutes')
  assert.equal(m.fmtDuration(7200), 'about 2.0 hours')
})

test('the trend needs two points and says which way it went', () => {
  const history = [{ date: '2026-12-01', db_bytes: 2 * GIB }, { date: '2026-12-02', db_bytes: 3 * GIB }]
  assert.equal(m.growthLine({ db_bytes: 3 * GIB, history: history.slice(0, 1) }), 'Not enough history yet')
  assert.equal(m.growthLine({ db_bytes: 3 * GIB, history }), 'Up 1.0 GiB since 2026-12-01')
  assert.equal(m.growthLine({ db_bytes: 1 * GIB, history }), 'Down 1.0 GiB since 2026-12-01')
})

test('the confirm lists what stops, and unread work is a warning, never nothing', () => {
  assert.match(m.stopLines({})[0], /could not be read/)
  assert.deepEqual(m.stopLines({ busy: [] }), ['Nothing is running right now.'])
  const eight = Array.from({ length: 8 }, (_, i) => ({ kind: 'Session', label: `s${i}` }))
  const lines = m.stopLines({ busy: eight })
  assert.equal(lines[0], 'This stops 8 running items:')
  assert.equal(lines.at(-1), 'and 2 more')
  assert.equal(m.stopLines({ busy: eight.slice(0, 1) })[0], 'This stops 1 running item:')
})

test('the time comes from the estimate, else from a last run that finished', () => {
  assert.equal(m.runSeconds({ estimate: { seconds: 10 }, last: { ok: true, seconds: 99 } }), 10)
  assert.equal(m.runSeconds({ last: { ok: true, seconds: 99 } }), 99)
  assert.equal(m.runSeconds({ last: { ok: false, seconds: 99 } }), null)
})

test('the pill never reads ok over an error, a run, a failure or a warning', () => {
  assert.equal(m.storeTone({ error: 'x', running: { since: '' } }).word, 'unreadable')
  assert.equal(m.storeTone({ running: { since: '' } }).word, 'compacting')
  assert.equal(m.storeTone({ started: true }).word, 'compacting')
  assert.equal(m.storeTone({ last: { ok: false }, warnings: [{ kind: 'disk', text: 'x' }] }).word, 'last run failed')
  assert.equal(m.storeTone({ warnings: [{ kind: 'disk', text: 'x' }] }).word, 'needs attention')
  assert.equal(m.storeTone({}).word, 'ok')
})

test('the page asks before it writes and the write carries the confirm', () => {
  const page = readFileSync(new URL('../src/components/SessionStore.tsx', import.meta.url), 'utf8')
  assert.ok(page.indexOf('await ask(') < page.indexOf('await postSessionStoreCompact('))
  assert.match(page, /if \(!ok\) return/)
  const data = readFileSync(new URL('../src/lib/sessionStoreData.ts', import.meta.url), 'utf8')
  assert.match(data, /confirm: true/)
  assert.match(data, /404 \? SESSION_STORE_OFF/)
})
