import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const capture = JSON.parse(readFileSync(new URL('./fixtures/deviceAccessCapture.json', import.meta.url), 'utf8'))

test('the capture holds the four cards of issue 395 in order, each with a title', () => {
  assert.deepEqual(
    capture.cards.map((c) => c.title),
    ['LAN sign-in and https', 'Trusted devices', 'Example phone app', 'Alerts while the app is closed (1 paired)'],
  )
  assert.equal(capture.route, '#/platform/host/devices')
  assert.match(capture.hostOnly, /^LAN access unavailable\. Device management only works from the Mac that runs the Ops Center\. Open it there\.$/)
})

test('the capture is plain ASCII with no semicolon, no em dash and no organisation data', () => {
  const raw = readFileSync(new URL('./fixtures/deviceAccessCapture.json', import.meta.url), 'utf8')
  for (const ch of raw) assert.ok(ch.charCodeAt(0) < 128, `non ASCII character ${ch.charCodeAt(0)}`)
  assert.ok(!raw.includes(String.fromCharCode(59)))
  assert.ok(!/\b(?:10|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d+\.\d+/.test(raw.replace(/192\.0\.2\.\d+/g, '')), 'only documentation addresses')
})
