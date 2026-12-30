// The words and rules of the alert pairing card (DESIGN.md 12.109), kept apart from the component so a test can check each one without a browser.
import type { PhoneConnection, PhoneDevice, PhoneStatus, PhoneTestAlert } from './data'

export type PairPhase = 'idle' | 'waiting' | 'paired' | 'expired' | 'failed' | 'cancelled'

/** The scan line. `app` is the app's own name when the consumer gives one, so the setting reads as it does on the phone. */
export const HOW_TO_SCAN = (seconds: number, app?: string | null) =>
  `In the app: Settings, Notifications, Alerts When ${app || 'the app'} Is Closed, Scan the code it shows. The phone Camera works too. The code hides in ${seconds} seconds.`

/** The heading: how many devices are paired, or the error in brackets when the list could not be read. */
export function alertsHeading(paired: number, error: string | null): string {
  return error ? `Alerts while the app is closed [${error}]` : `Alerts while the app is closed (${paired} paired)`
}

/** The message under the buttons for each state of a pairing. Idle says nothing. */
export function pairMessage(phase: PairPhase, detail?: string): string {
  if (phase === 'waiting') return 'Waiting for the phone to scan the code.'
  if (phase === 'paired') return 'The device is paired.'
  if (phase === 'expired') return 'The code expired. Press New pairing code to try again.'
  if (phase === 'cancelled') return 'Pairing was cancelled.'
  if (phase === 'failed') return `Pairing failed${detail ? `: ${detail}` : '.'}`
  return ''
}

/** Whether the pair button may be pressed: the connection section says ready, or without it no plugin check is false. */
export function canPair(connection: PhoneConnection | null | undefined, status: PhoneStatus): boolean {
  const info = connection && connection.available ? connection.connection : null
  if (info) return info.alerts === 'ready'
  return status.plugin_pinned !== false && status.plugin_matches_pin !== false
}

/** What a test alert to every device came to, naming each device that failed. */
export function testAlertMessage(r: PhoneTestAlert, devices: PhoneDevice[]): string {
  if (r.total === 0) return 'No device is paired, so no test alert was sent.'
  const lead = `Test alert delivered to ${r.sent} of ${r.total} ${r.total === 1 ? 'device' : 'devices'}`
  if (r.failed.length === 0) return `${lead}.`
  const name = (id: string) => devices.find((d) => d.id === id)?.name || id
  return `${lead}. Failed: ${r.failed.map((f) => (f.detail ? `${name(f.id)} (${f.detail})` : name(f.id))).join(', ')}.`
}
