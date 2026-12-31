// Date: 2026-12-31
// The agent update page decisions: the slot is off on a 404, a failed check is never worded as up to date and never allows the button, the
// local customisation row is absent when no check command is set, the second confirm never reads an unreadable list as nothing, and the
// page asks before the write, which always carries the confirm.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import * as m from '../src/lib/agentUpdateSlot.ts'

const chk = (state, extra = {}) => ({ state, target: 'stable v1.1.2 (0123456789ab)', channel: 'stable', detail: '', at: 'then', ...extra })

test('the slot is off only when marked off, unknown until answered', () => {
  assert.equal(m.agentUpdateSlot(null), 'unknown')
  assert.equal(m.agentUpdateSlot(m.AGENT_UPDATE_OFF), 'off')
  assert.equal(m.agentUpdateSlot({ can_update: false }), 'on')
})

test('every verdict has its own line and a failed check says it does not know', () => {
  assert.match(m.checkLine({ can_update: false, check: chk('available') }), /^Update available: stable v1\.1\.2 \(0123456789ab\)\. checked then\.$/)
  assert.match(m.checkLine({ can_update: false, check: chk('current') }), /^Up to date on the stable channel/)
  assert.match(m.checkLine({ can_update: false, check: chk('ahead') }), /newer than the selected release/)
  assert.match(m.checkLine({ can_update: false, check: chk('held') }), /^Holding at this build/)
  const failed = m.checkLine({ can_update: false, check: chk('failed', { detail: 'no route to host' }) })
  assert.match(failed, /so I do not know/)
  assert.match(failed, /no route to host/)
  assert.doesNotMatch(failed, /up to date/i)
  assert.equal(m.checkLine({ can_update: false }), 'Not checked yet')
  assert.equal(m.checkLine({ can_update: false, refreshing: true }), 'Checking now')
  assert.equal(m.checkLine({ can_update: false, refreshing: true, check: null, check_discarded: 'Dropped because.' }), 'Dropped because.')
})

test('the local customisation row is absent without a check command and says what it found with one', () => {
  assert.equal(m.patchLine({ can_update: false, patches: null, patches_checked: false }), null)
  assert.equal(m.patchLine({ can_update: false }), null)
  assert.equal(m.patchLine({ can_update: false, patches_checked: true, patches: null }), 'Not read yet')
  assert.match(m.patchLine({ can_update: false, patches_checked: true, patches: { state: 'present', at: 'now' } }), /^In place/)
  assert.match(m.patchLine({ can_update: false, patches_checked: true, patches: { state: 'missing', detail: 'step 3' } }), /^Not in place\. step 3/)
  assert.match(m.patchLine({ can_update: false, patches_checked: true, patches: { state: 'unknown', detail: '' } }), /^Cannot tell\./)
})

test('the record and the last run read in plain words', () => {
  assert.match(m.recordLine({ can_update: false }), /^No record yet/)
  const rec = { at: '2026-12-31T15:00:00Z', state: 'attention', trigger: 'update', detail: 'step 3 failed', head: 'abc' }
  assert.match(m.recordLine({ can_update: false, after_update: rec }), /\(after an update\): needs a person\. step 3 failed$/)
  assert.match(m.recordLine({ can_update: false, after_update: { ...rec, trigger: 'release', state: 'ok', detail: '' } }), /after a new release\): the step is in place\.$/)
  assert.equal(m.runLine({ can_update: false }), 'Never run from here.')
  assert.match(m.runLine({ can_update: false, run: { state: 'running', running: true, anyway: true } }), /running, started with Update anyway/)
  assert.match(m.runLine({ can_update: false, run: { state: 'finished', running: false, ok: true, seconds: 600 } }), /finished, took about 10 minutes\.$/)
  assert.match(m.runLine({ can_update: false, run: { state: 'finished', running: false, ok: false, exit_code: 3, seconds: 5 } }), /failed with exit code 3, took 5 seconds\./)
  assert.match(m.runLine({ can_update: false, run: { state: 'lost', running: false, error: 'stopped' } }), /: stopped$/)
})

test('the second confirm lists what is cut off, and an unread list is a warning, never nothing', () => {
  assert.match(m.busyLines([], true)[0], /could not be read/)
  assert.equal(m.busyLines([], false)[0], 'The agent is not idle.')
  const eight = Array.from({ length: 8 }, (_, i) => `session: s${i}`)
  const lines = m.busyLines(eight, false)
  assert.equal(lines[0], 'The agent is running 8 items:')
  assert.equal(lines.at(-1), 'and 2 more')
  assert.equal(m.busyLines(eight.slice(0, 1), false)[0], 'The agent is running 1 item:')
})

test('the pill never reads up to date over an error, a run, a failed check or a missing customisation', () => {
  const base = { can_update: false }
  assert.equal(m.updateTone({ ...base, error: 'x', check: chk('current') }).word, 'unreadable')
  assert.equal(m.updateTone({ ...base, run: { state: 'running', running: true }, check: chk('current') }).word, 'updating')
  assert.equal(m.updateTone({ ...base, marker: true, check: chk('current') }).word, 'updating elsewhere')
  assert.equal(m.updateTone({ ...base, run: { state: 'finished', running: false, ok: false }, check: chk('current') }).word, 'needs attention')
  assert.equal(m.updateTone({ ...base, patches: { state: 'missing' }, check: chk('current') }).word, 'needs attention')
  assert.equal(m.updateTone({ ...base, check: chk('failed') }).word, 'check failed')
  assert.equal(m.updateTone({ ...base, check: chk('available') }).word, 'update available')
  assert.equal(m.updateTone({ ...base }).word, 'not checked')
  assert.equal(m.updateTone({ ...base, check: chk('current') }).word, 'up to date')
})

test('the page asks before it writes and every write carries the confirm', () => {
  const page = readFileSync(new URL('../src/components/AgentUpdate.tsx', import.meta.url), 'utf8')
  assert.ok(page.indexOf('const ok = await ask(') < page.indexOf('if (ok) await send(false)'))
  assert.equal(page.split('postAgentUpdate(').length, 2, 'one write, inside send, which is reached only after a confirm')
  assert.match(page, /if \(ok\) await send\(false\)/)
  assert.match(page, /if \(second\) \{\s*await send\(true\)/)
  assert.match(page, /disabledReason=\{updateReason\}/)
  assert.doesNotMatch(page, /\bdisabled=\{/)
  const data = readFileSync(new URL('../src/lib/agentUpdateData.ts', import.meta.url), 'utf8')
  assert.match(data, /confirm: true, anyway/)
  assert.match(data, /404\) return AGENT_UPDATE_OFF/)
})
