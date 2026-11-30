// The words of the app connection section (DESIGN.md 12.108), kept apart from the component so a test can check each line without a browser.
import type { PhoneAlertState, PhoneConnectionInfo } from './data'

export const INSTALL_STEP = 'Install the push plugin from its pinned commit: python3 hermes/phone_access.py plugin'

export const HOST_ONLY = 'Pairing only works from the Mac that runs the Ops Center. Open it there.'
export const REVOKE = 'Anyone who scans a code can use Hermes on this Mac. To revoke it, change API_SERVER_KEY in ~/.hermes/.env and restart the gateway.'
export const STEPS = [
  'Pick the address the phone can reach. A phone on another subnet or VPN cannot resolve a .local name, so use the IP address.',
  'Scan with the Camera app or the app (Settings, add server, scan a code). The address and API key fill in.',
  'The code carries the API key and hides itself after 60 seconds.',
]

/** The chat connection line, built from the known words only. */
export function chatLine(c: PhoneConnectionInfo): string {
  const api = c.api_up === true ? 'is up on this Mac' : c.api_up === false ? 'is down, it starts with the gateway' : 'is not known'
  const front = c.front_up === true ? `https front is up on port ${c.front_port ?? '?'}` : c.front_up === false ? 'https front is down' : ''
  return `Chat connection (Hermes API server): ${api}${front ? `, ${front}` : ''}. The app only lists sessions the desktop app shows.`
}

/** The alerts line: which of the plugin's states it is in, and what to do when it is ready. */
export function alertsLine(alerts: PhoneAlertState | null, plugin: string | null): string {
  if (alerts === 'not_installed') return 'plugin not installed'
  if (alerts === 'not_enabled') return 'plugin installed but not enabled'
  if (alerts === 'not_pinned') return 'plugin not at the pinned version'
  if (alerts === 'ready') return `${['plugin', plugin, 'is installed and enabled.'].filter(Boolean).join(' ')} Pair the phone in the app, Settings, Notifications.`
  return 'not known'
}
