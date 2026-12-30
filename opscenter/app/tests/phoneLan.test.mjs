import assert from 'node:assert/strict'
import { test } from 'node:test'
import { cardTitle, hasLogin, httpsLine, LAN_HOST_ONLY, LAN_HTTPS_OFF, LAN_LIMITS, loginLine, showTrust, stepPrefix, trustSteps } from '../src/lib/phoneLan.ts'

const FP = Array.from({ length: 32 }, () => 'AB').join(':')
const on = {
  lan_login: true,
  https: true,
  dns: 'host.local',
  server_expires: '2027-02-01',
  ca_fingerprint: FP,
  open_url: 'https://host.local:8443/',
  named_trust_url: 'http://host.local:8080/lan-trust',
  targets: [
    { host: '192.0.2.10', trust_url: 'http://192.0.2.10:8080/lan-trust', open_url: 'https://192.0.2.10:8443/' },
    { host: 'host.local', trust_url: 'http://host.local:8080/lan-trust', open_url: 'https://host.local:8443/' },
  ],
}

test('the login line says who can reach the server, and an unknown fact never reads as on', () => {
  assert.equal(loginLine(on), 'Phones and laptops on the network sign in with the username and password.')
  assert.equal(loginLine({ ...on, lan_login: false }), 'The phone needs this certificate before the app can connect. No LAN login is set, so the Ops Center itself opens on this Mac only.')
  assert.equal(loginLine({ ...on, lan_login: null }), 'Whether a LAN login is set is not known.')
})

test('the https line names the host and the expiry, says what to run when off, and says unknown when it is', () => {
  assert.equal(httpsLine(on), 'https is on (host.local). Plain http only redirects. Server certificate valid until 2027-02-01.')
  assert.equal(httpsLine({ ...on, dns: null, server_expires: null }), 'https is on. Plain http only redirects. Server certificate valid until unknown.')
  assert.equal(httpsLine({ ...on, https: false }), LAN_HTTPS_OFF)
  assert.equal(httpsLine({ ...on, https: null }), 'Whether https is on is not known.')
})

test('the trust steps list every address, then the fingerprint and the named link only when they exist', () => {
  const steps = trustSteps(on)
  assert.equal(steps.length, 5)
  assert.match(steps[1], /^Open https:\/\/192\.0\.2\.10:8443\/ or https:\/\/host\.local:8443\/ on the phone and sign in as the LAN user\.$/)
  assert.equal(steps[2], 'Tick Trust this device. It then shows in the list below.')
  assert.equal(steps[3], `Fingerprint to compare on the phone (SHA-256 of the certificate): ${FP}`)
  assert.equal(trustSteps({ ...on, ca_fingerprint: null, named_trust_url: null }).length, 3)
})

test('with no LAN login the card is the certificate step only: no sign in, no Trust this device, and its own title', () => {
  const none = { ...on, lan_login: false }
  assert.equal(hasLogin(none), false)
  assert.equal(cardTitle(none), 'Step 1: Trust the certificate')
  assert.equal(stepPrefix(none, 2), 'Step 2: ')
  assert.equal(stepPrefix(on, 2), '', 'a host with a login keeps its titles')
  assert.equal(stepPrefix(null, 3), '', 'unknown facts number nothing')
  assert.equal(stepPrefix({ ...none, https: false }, 2), '', 'no certificate step, so no numbering')
  const steps = trustSteps(none)
  assert.equal(steps.length, 7)
  assert.match(steps[1], /Download the authority certificate/)
  assert.match(steps[2], /VPN & Device Management.*Install/)
  assert.match(steps[3], /Certificate Trust Settings/)
  assert.ok(!steps.join(' ').match(/sign in|LAN user|Tick Trust/), 'nothing tells the reader to use a login that does not exist')
  assert.equal(hasLogin({ ...on, lan_login: null }), true, 'an unknown login changes nothing')
  assert.equal(cardTitle(on), 'LAN sign-in and https')
})

test('the trust section needs https on and an address', () => {
  assert.equal(showTrust(on), true)
  assert.equal(showTrust({ ...on, https: false }), false)
  assert.equal(showTrust({ ...on, https: null }), false)
  assert.equal(showTrust({ ...on, targets: [] }), false)
})

test('the fixed copy states the limits and the host only rule, with no semicolon or em dash', () => {
  assert.match(LAN_LIMITS, /no audit trail/)
  assert.match(LAN_LIMITS, /bearer token/)
  assert.match(LAN_LIMITS, /unencrypted/)
  assert.equal(LAN_HOST_ONLY, 'LAN access unavailable. Device management only works from the Mac that runs the Ops Center. Open it there.')
  for (const t of [LAN_LIMITS, LAN_HOST_ONLY, LAN_HTTPS_OFF, ...trustSteps(on)]) assert.ok(!t.includes(String.fromCharCode(59)) && !t.includes(String.fromCharCode(8212)))
})
