// The Run now button of the scheduled job dialog (src/lib/jobRun.ts and pages/infra/JobModal.tsx).
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { runNowButton } from '../src/lib/jobRun.ts'

test('no cron pulse route means no button', () => {
  assert.equal(runNowButton({ enabled: true }, false, false), null)
  assert.equal(runNowButton({ enabled: false }, false, true), null)
})

test('an enabled job gets a live button and carries the running state', () => {
  assert.deepEqual(runNowButton({ enabled: true }, true, false), { label: 'Run now', loading: false })
  assert.equal(runNowButton({ enabled: true }, true, true)?.loading, true)
})

test('a paused job shows the button disabled with the reason', () => {
  const b = runNowButton({ enabled: false }, true, false)
  assert.equal(b?.label, 'Run now')
  assert.match(b?.disabledReason ?? '', /resume it first/)
})

test('the dialog posts through the cron run helper and shows the result in a toast', () => {
  const src = readFileSync(new URL('../src/pages/infra/JobModal.tsx', import.meta.url), 'utf8')
  assert.match(src, /postCronRun\(j\.id\)/)
  assert.match(src, /runNowButton\(j, !!pulse, running\)/)
  assert.match(src, /Already running or queued/)
  assert.match(src, /Could not start the job/)
})
