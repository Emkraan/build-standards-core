// Date: 2026-12-16
// Purpose: the Plans Follow up session picker sits behind the optional runtime `sessions` verb. Off (no runtime, no verb, a bad
// answer) the Follow up button starts a session at once and the modal is never mounted. On, the button opens the modal, which
// lists chats and sends the picked id. The pieces are checked as the pure functions and as source.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { pickerOn, RUNTIME_OFF, runtimeCaps } from '../src/lib/runtimeCaps.ts'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('null state: no runtime, no flag or a malformed answer keeps the picker off', () => {
  assert.deepEqual(runtimeCaps({ sessions: {}, runtime: { configured: false, state: 'no runtime configured' } }), RUNTIME_OFF)
  assert.deepEqual(runtimeCaps({ sessions: {}, runtime: { configured: true } }), RUNTIME_OFF)
  assert.deepEqual(runtimeCaps({ runtime: { configured: true, sessions: 'yes' } }), RUNTIME_OFF)
  for (const bad of [null, undefined, 7, 'x', {}, { runtime: null }]) assert.deepEqual(runtimeCaps(bad), RUNTIME_OFF)
  assert.equal(pickerOn(RUNTIME_OFF), false)
  assert.equal(pickerOn(null), false)
  assert.equal(pickerOn(undefined), false)
})

test('on state: a configured runtime that declared the verb turns the picker on', () => {
  const caps = runtimeCaps({ sessions: {}, runtime: { configured: true, sessions: true } })
  assert.deepEqual(caps, { sessions: true })
  assert.equal(pickerOn(caps), true)
  // a flag without a configured runtime never counts
  assert.equal(pickerOn(runtimeCaps({ runtime: { configured: false, sessions: true } })), false)
})

test('the page opens the modal only when the picker is on and otherwise posts at once', () => {
  const src = read('../src/pages/Plans.tsx')
  assert.match(src, /if \(pickerOn\(caps\)\) \{\s*setPicking\(p\)\s*return\s*\}\s*setBusy\(`follow-\$\{p\.slug\}`\)/)
  assert.match(src, /\{picking && <FollowUpModal key=\{picking\.slug\} p=\{picking\} onClose=\{\(\) => setPicking\(null\)\} \/>\}/)
})

test('the modal sends a picked id only for an existing session and blocks until one is picked', () => {
  const src = read('../src/components/PlanFollowUp.tsx')
  assert.match(src, /postPlanFollowUp\(p\.slug, ctx\.trim\(\), target === 'existing' \? pick : ''\)/)
  assert.match(src, /const blocked = target === 'existing' && !pick/)
  assert.match(src, /disabledReason=\{blocked \? 'Pick a chat first' : undefined\}/)
  assert.match(src, /role="radiogroup"/)
})

test('the data layer sends session_id only when set and reads the chats from the runtime route', () => {
  const src = read('../src/lib/data.ts')
  assert.match(src, /\{ slug, context, session_id: sessionId \|\| undefined \}/)
  assert.match(src, /api\/runtime\/sessions\?q=/)
})
