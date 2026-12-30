// The words of the app connection section (DESIGN.md 12.108), kept apart from the component so a test can check each line without a browser.
import type { PhoneAlertState, PhoneConnectionInfo } from './data'

export const INSTALL_STEP = 'Install the push plugin from its pinned commit: python3 hermes/phone_access.py plugin'

export const REVOKE = 'Anyone who scans a code can use Hermes on this Mac. To revoke it, change API_SERVER_KEY in ~/.hermes/.env and restart the gateway.'
export const STEPS = [
  'Pick the address the phone can reach. A phone on another subnet or VPN cannot resolve a .local name, so use the IP address.',
  'Point the phone Camera at the code, or in the app choose Scan a setup code (on the first screen, or under Settings, Connection, Set up connection). The address and API key fill in.',
  'The code carries the API key and hides itself after 60 seconds.',
  'If the app says no server answered, turn on full trust for the certificate on the phone, then test again.',
]

/** The chat connection line, built from the known words only. */
export function chatLine(c: PhoneConnectionInfo): string {
  const api = c.api_up === true ? 'is up on this Mac' : c.api_up === false ? 'is down, it starts with the gateway' : 'is not known'
  const front = c.front_up === true ? `https front is up on port ${c.front_port ?? '?'}` : c.front_up === false ? 'https front is down' : ''
  return `Chat connection (Hermes API server): ${api}${front ? `, ${front}` : ''}.`
}

/** The alerts line: which of the plugin's states it is in, and what to do when it is ready. */
export function alertsLine(alerts: PhoneAlertState | null, plugin: string | null): string {
  if (alerts === 'not_installed') return 'plugin not installed'
  if (alerts === 'not_enabled') return 'plugin installed but not enabled'
  if (alerts === 'not_pinned') return 'plugin not at the pinned version'
  if (alerts === 'ready') return `${['plugin', plugin, 'is installed and enabled.'].filter(Boolean).join(' ')} Pair the phone with the button in the alerts card below.`
  return 'not known'
}

/** The alerts line with the plugin version when the server gave one (issue 404, 2d). */
export function statusLine(c: PhoneConnectionInfo): string {
  const v = c.version ? ` Version ${c.version}.` : ''
  return `Alerts while the app is closed: ${alertsLine(c.alerts, c.alerts_plugin)}${v}`
}

/** The reason a code button is disabled, said up front: the connection is down, or the consumer's own blocker sentence. Null when a code can be asked for. */
export function codeBlocker(c: PhoneConnectionInfo): string | null {
  if (c.state !== 'running') return 'The app connection is down, so no pairing code can be made.'
  return c.connect_blocker || null
}

/** The label of one pairing button: a host name or an IP, each its own button. */
export const codeLabel = (address: string): string => `Show pairing code for ${address}`

/** An error under a card says which action failed, so a failed code is never read as a failed connection (issue 404, 2e). */
export function failure(action: 'code' | 'test', address: string, e: unknown): string {
  const why = String(e).replace(/^Error: /, '')
  return action === 'code' ? `Pairing code for ${address} failed: ${why}` : `Connection test failed: ${why}`
}
