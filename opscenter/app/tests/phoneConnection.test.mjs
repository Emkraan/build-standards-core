import assert from 'node:assert/strict'
import { test } from 'node:test'
import { alertsLine, chatLine, HOST_ONLY, INSTALL_STEP, REVOKE, STEPS } from '../src/lib/phoneConnection.ts'

const up = { name: null, state: 'running', api_up: true, front_up: true, front_port: 8443, alerts: 'ready', alerts_plugin: 'push-plugin', addresses: [] }

test('the chat line names the API server and the https front, and says what the app lists', () => {
  assert.equal(
    chatLine(up),
    'Chat connection (Hermes API server): is up on this Mac, https front is up on port 8443. The app only lists sessions the desktop app shows.',
  )
  assert.match(chatLine({ ...up, api_up: false, front_up: false }), /is down, it starts with the gateway, https front is down\./)
  assert.match(chatLine({ ...up, api_up: null, front_up: null }), /: is not known\. The app only/, 'an unknown check never reads as up')
})

test('the alerts line has one sentence for each state of the plugin', () => {
  assert.equal(alertsLine('not_installed', null), 'plugin not installed')
  assert.equal(alertsLine('not_enabled', 'push-plugin'), 'plugin installed but not enabled')
  assert.equal(alertsLine('not_pinned', 'push-plugin'), 'plugin not at the pinned version')
  assert.equal(alertsLine('ready', 'push-plugin'), 'plugin push-plugin is installed and enabled. Pair the phone in the app, Settings, Notifications.')
  assert.equal(alertsLine('ready', null), 'plugin is installed and enabled. Pair the phone in the app, Settings, Notifications.')
  assert.equal(alertsLine(null, null), 'not known')
})

test('the fixed copy says what to do, what the code carries, and how to revoke it', () => {
  assert.equal(STEPS.length, 3)
  assert.match(STEPS[0], /use the IP address/)
  assert.match(STEPS[2], /hides itself after 60 seconds/)
  assert.match(HOST_ONLY, /Pairing only works from the Mac that runs the Ops Center/)
  assert.match(REVOKE, /API_SERVER_KEY/)
  assert.match(INSTALL_STEP, /^Install the push plugin/)
  for (const t of [HOST_ONLY, REVOKE, INSTALL_STEP, ...STEPS]) assert.ok(!t.includes(String.fromCharCode(59)) && !t.includes(String.fromCharCode(8212)), 'no semicolon or em dash in the copy')
})
