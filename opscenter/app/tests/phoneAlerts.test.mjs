import assert from 'node:assert/strict'
import { test } from 'node:test'
import { alertsHeading, canPair, HOW_TO_SCAN, pairedWhen, pairMessage, testAlertMessage } from '../src/lib/phoneAlerts.ts'

const status = { api_reachable: true, edge_covers_host: true, plugin_pinned: true, plugin_matches_pin: true, only_api_connected: null }
const conn = (alerts) => ({ available: true, fetched_utc: 'x', host_only: false, error: null, connection: { name: null, state: 'running', api_up: true, front_up: true, front_port: 1, alerts, alerts_plugin: null, addresses: [] } })
const devs = [
  { id: 'a', name: 'Phone A', kind: null, paired_at: null, last_seen: null },
  { id: 'b', name: null, kind: null, paired_at: null, last_seen: null },
]

test('the heading counts the paired devices, or shows the error in brackets', () => {
  assert.equal(alertsHeading(0, null), 'Alerts while the app is closed (0 paired)')
  assert.equal(alertsHeading(3, null), 'Alerts while the app is closed (3 paired)')
  assert.equal(alertsHeading(3, 'the source failed'), 'Alerts while the app is closed [the source failed]')
})

test('each state of a pairing has its own message and idle has none', () => {
  assert.equal(pairMessage('waiting'), 'Waiting for the phone to scan the code.')
  assert.equal(pairMessage('paired'), 'The device is paired.')
  assert.equal(pairMessage('expired'), 'The code expired. Press New pairing code to try again.')
  assert.equal(pairMessage('cancelled'), 'Pairing was cancelled.')
  assert.equal(pairMessage('failed'), 'Pairing failed.')
  assert.equal(pairMessage('failed', 'no relay'), 'Pairing failed: no relay')
  assert.equal(pairMessage('idle'), '')
})

test('the scan line names the setting and the seconds', () => {
  assert.equal(HOW_TO_SCAN(42), 'In the app: Settings, Notifications, Alerts When the app Is Closed, Scan the code it shows. The phone Camera works too. The code hides in 42 seconds.')
  assert.match(HOW_TO_SCAN(42, 'Example'), /Alerts When Example Is Closed, Scan the code it shows/)
})

test('pairing is allowed when the connection section says ready, and otherwise unless a plugin check is false', () => {
  assert.equal(canPair(conn('ready'), status), true)
  for (const a of ['not_installed', 'not_enabled', 'not_pinned', null]) assert.equal(canPair(conn(a), status), false, String(a))
  assert.equal(canPair(undefined, status), true)
  assert.equal(canPair(null, status), true)
  assert.equal(canPair({ available: false }, status), true)
  assert.equal(canPair(undefined, { ...status, plugin_pinned: false }), false)
  assert.equal(canPair(undefined, { ...status, plugin_matches_pin: false }), false)
  assert.equal(canPair(undefined, { ...status, plugin_pinned: null, plugin_matches_pin: null }), true, 'unknown does not block')
})

test('the test alert result counts devices and names each one that failed', () => {
  assert.equal(testAlertMessage({ total: 0, sent: 0, failed: [] }, devs), 'No device is paired, so no test alert was sent.')
  assert.equal(testAlertMessage({ total: 1, sent: 1, failed: [] }, devs), 'Test alert delivered to 1 of 1 device.')
  assert.equal(testAlertMessage({ total: 2, sent: 2, failed: [] }, devs), 'Test alert delivered to 2 of 2 devices.')
  assert.equal(
    testAlertMessage({ total: 2, sent: 0, failed: [{ id: 'a', detail: 'offline' }, { id: 'b', detail: null }] }, devs),
    'Test alert delivered to 0 of 2 devices. Failed: Phone A (offline), b.',
  )
})

test('a pairing known only by its day shows the day, never hours counted from midnight', () => {
  assert.equal(pairedWhen('2026-12-30', () => '22h ago'), 'paired on 2026-12-30')
  assert.equal(pairedWhen('2026-12-30T20:00:00Z', () => '2h ago'), 'paired 2h ago')
})
