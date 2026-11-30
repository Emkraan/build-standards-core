import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  SIGN_OUT_ALL_BODY,
  SIGN_OUT_ALL_TITLE,
  SIGN_OUT_BODY,
  signedOutMessage,
  signOutTitle,
  TRUSTED_COLUMNS,
  TRUSTED_EMPTY,
  TRUSTED_NOTE,
  trustedUntil,
} from '../src/lib/phoneTrusted.ts'

test('the columns and the footnote are the ones of the capture', () => {
  assert.deepEqual([...TRUSTED_COLUMNS], ['Device', 'Last used', 'Trusted until', ''])
  assert.equal(TRUSTED_NOTE, 'A new password also signs every device out. Each use extends a device by 180 days.')
  assert.match(TRUSTED_EMPTY, /^No trusted devices\./)
})

test('trusted until is a plain date, and an unreadable or missing time is unknown never a date', () => {
  assert.equal(trustedUntil('2027-05-29'), 'May 29, 2027')
  assert.equal(trustedUntil('2027-05-29T12:00:00Z').includes('2027'), true)
  assert.equal(trustedUntil(null), 'unknown')
  assert.equal(trustedUntil('soon'), 'unknown')
})

test('the confirmations name the device and say what happens, and the result counts devices', () => {
  assert.equal(signOutTitle('iPhone Safari from 192.0.2.7'), 'Sign out iPhone Safari from 192.0.2.7?')
  assert.match(SIGN_OUT_BODY, /must sign in with the password again/)
  assert.equal(SIGN_OUT_ALL_TITLE, 'Sign out every trusted device?')
  assert.match(SIGN_OUT_ALL_BODY, /Every phone and laptop must sign in again/)
  assert.equal(signedOutMessage(1), 'Signed out 1 device.')
  assert.equal(signedOutMessage(3), 'Signed out 3 devices.')
  assert.equal(signedOutMessage(null), 'Signed out.')
  for (const t of [TRUSTED_NOTE, TRUSTED_EMPTY, SIGN_OUT_BODY, SIGN_OUT_ALL_BODY]) assert.ok(!t.includes(String.fromCharCode(59)) && !t.includes(String.fromCharCode(8212)))
})
