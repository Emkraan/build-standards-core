import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setTimeZone, stampOrText } from '../src/lib/time.ts'

test('an extension row shows an ISO stamp in local time and any other text as it came', () => {
  setTimeZone('America/New_York')
  assert.equal(stampOrText('2026-12-07T14:41:24Z'), 'Dec 7, 2026, 9:41 AM EST')
  for (const own of ['Week 3', '2026-12-07', 'soon', '2026-99-99T99:99:99Z']) assert.equal(stampOrText(own), own)
})
