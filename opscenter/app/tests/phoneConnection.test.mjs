import assert from 'node:assert/strict'
import { test } from 'node:test'
import { alertsLine, chatLine, INSTALL_STEP, REVOKE, STEPS } from '../src/lib/phoneConnection.ts'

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
  assert.match(REVOKE, /API_SERVER_KEY/)
  assert.match(INSTALL_STEP, /^Install the push plugin/)
  for (const t of [REVOKE, INSTALL_STEP, ...STEPS]) assert.ok(!t.includes(String.fromCharCode(59)) && !t.includes(String.fromCharCode(8212)), 'no semicolon or em dash in the copy')
})

import { codeBlocker, codeLabel, failure, statusLine } from '../src/lib/phoneConnection.ts'

test('issue 404: the version joins the alerts line, a blocker disables the codes with its own sentence, and a failure names its action', () => {
  assert.match(statusLine({ ...up, version: '1.4.2' }), /installed and enabled\. Pair the phone in the app, Settings, Notifications\. Version 1\.4\.2\.$/)
  assert.doesNotMatch(statusLine(up), /Version/)
  assert.equal(codeBlocker(up), null)
  assert.match(codeBlocker({ ...up, state: 'down' }), /is down/)
  assert.equal(codeBlocker({ ...up, connect_blocker: 'No connection link format is set. Set X.' }), 'No connection link format is set. Set X.')
  assert.equal(codeLabel('host.local'), 'Show pairing code for host.local')
  assert.equal(failure('code', '192.0.2.10', new Error('no link command is set')), 'Pairing code for 192.0.2.10 failed: no link command is set')
  assert.equal(failure('test', '', new Error('x')), 'Connection test failed: x')
})
