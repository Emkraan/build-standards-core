// Date: 2026-12-31
// The chat approvals panel decisions: the feature is off on a 404, a command is approved once or denied and nothing wider, a password or
// secret prompt is only linked, and a list that could not be read in full is never drawn as an empty one.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import * as m from '../src/lib/chatApprovals.ts'

const base = { generated_utc: '', items: [], reporting: [{ pid: 1, kind: 'serve', updated_utc: '' }], complete: true, unreadable: {}, problems: [] }
const item = (over) => ({
  id: 'gate:1',
  kind: 'command',
  source: 'x',
  digest: 'a'.repeat(24),
  answerable: true,
  reason: '',
  created_utc: '',
  age_s: 5,
  chat: { id: '', title: '', link: '' },
  ...over,
})

test('only a password, secret or code prompt is link only', () => {
  assert.equal(m.linkOnly('secret'), true)
  assert.equal(m.linkOnly('prompt'), true)
  for (const k of ['command', 'question', 'card']) assert.equal(m.linkOnly(k), false)
})

test('a complete empty list is hidden and anything else is drawn', () => {
  assert.equal(m.panelView(null), 'hidden')
  assert.equal(m.panelView(base), 'hidden')
  assert.equal(m.panelView({ ...base, items: [item({})] }), 'list')
})

test('a quiet list is never shown as an empty one', () => {
  assert.equal(m.panelView({ ...base, reporting: [], complete: false }), 'silent')
  assert.equal(m.panelView({ ...base, complete: false, problems: ['cannot read 4.json'] }), 'partial')
  assert.equal(m.panelView({ ...base, complete: false, unreadable: { '4:gate': 'unreadable: moved' } }), 'partial')
  assert.deepEqual(m.readProblems({ ...base, problems: ['a'], unreadable: { k: 'v' } }), ['a', 'k: v'])
})

test('only applied and handed off are a success', () => {
  assert.equal(m.answerOk({ status: 'applied', detail: '' }), true)
  assert.equal(m.answerOk({ status: 'handed_off', detail: '' }), true)
  for (const s of ['gone', 'changed', 'refused', 'failed']) assert.equal(m.answerOk({ status: s, detail: '' }), false)
})

test('titles say what is asked, and the card title falls back when an app card has none', () => {
  assert.equal(m.titleOf(item({})), 'Approve a command')
  assert.equal(m.titleOf(item({ kind: 'question' })), 'A chat has a question')
  assert.equal(m.titleOf(item({ kind: 'card' })), 'An app card')
  assert.equal(m.titleOf(item({ kind: 'secret' })), 'A chat needs a password, secret or code')
})

test('the panel offers approve once and deny for a command and no wider choice', () => {
  const page = readFileSync(new URL('../src/components/ChatApprovals.tsx', import.meta.url), 'utf8')
  assert.match(page, /choice: 'once'/)
  assert.match(page, /choice: 'deny'/)
  assert.doesNotMatch(page, /choice: 'always'|choice: 'session'/)
  assert.match(page, /linkOnly\(item\.kind\) && <LinkOnlyBody/)
  assert.match(page, /if \(!data\.configured\) return null/)
})

test('the store treats a 404 as off and the answer names one request and its digest', () => {
  const data = readFileSync(new URL('../src/lib/chatApprovalsData.ts', import.meta.url), 'utf8')
  assert.match(data, /res\.status === 404\) return WAITING_OFF/)
  const page = readFileSync(new URL('../src/components/ChatApprovals.tsx', import.meta.url), 'utf8')
  assert.match(page, /id: item\.id, digest: item\.digest/)
})

test('the record of answers shows when there are rows or a problem reading it, and only applied or handed off counts as landed', () => {
  const row = { at_utc: '2026-12-31T10:00:00Z', id: 'gate:1', kind: 'command', what: 'x', choice: 'approve once', chat: '', status: 'applied', via: 'this computer' }
  assert.equal(m.recordShown(base), false)
  assert.equal(m.recordShown({ ...base, recent: [] }), false)
  assert.equal(m.recordShown({ ...base, recent: [row] }), true)
  assert.equal(m.recordShown({ ...base, record_problem: '1 line of the record of answers cannot be read' }), true)
  assert.equal(m.landed('applied'), true)
  assert.equal(m.landed('handed_off'), true)
  for (const s of ['gone', 'changed', 'refused', 'failed']) assert.equal(m.landed(s), false)
})

test('the panel keeps showing the record when nothing waits, and an answer that did not land is drawn as not applied', () => {
  const page = readFileSync(new URL('../src/components/ChatApprovals.tsx', import.meta.url), 'utf8')
  assert.match(page, /view === 'hidden'\) return recordShown\(data\)/)
  assert.match(page, /not applied: \$\{r\.status\}/)
  assert.match(page, /Answered here in the last 24 hours/)
})
