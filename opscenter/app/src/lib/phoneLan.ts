// The words of the LAN sign in card (DESIGN.md 12.110, standards/local-ops-app.md section 22), kept apart from the component so a test can check each line
// without a browser. Every line is built from the known facts only: an unknown fact reads as unknown and never as on.
import type { PhoneLanInfo } from './data'

export const LAN_TITLE = 'LAN sign-in and https'
export const TRUST_TITLE = 'Trust the certificate'

/** With no LAN login the page is only the pairing of a phone, so its cards are numbered in the order to do them. Empty when there is a login, or when the facts are not known. */
export const stepPrefix = (lan: PhoneLanInfo | null | undefined, step: 1 | 2 | 3): string => (lan && !hasLogin(lan) && showTrust(lan) ? `Step ${step}: ` : '')
export const LAN_HOST_ONLY = 'LAN access unavailable. Device management only works from the Mac that runs the Ops Center. Open it there.'
export const LAN_LIMITS =
  'One shared login gives no audit trail of who signed in. A trusted device is a bearer token, so anyone holding the unlocked device has access. Before https is set up the password and cookie cross the network unencrypted.'
export const LAN_HTTPS_OFF = 'https is off. Run the LAN https setup command on this Mac, then restart the server.'

/** Whether the card may speak of signing in. Only a known absence of a login hides it, so an unknown fact changes nothing. */
export const hasLogin = (lan: PhoneLanInfo): boolean => lan.lan_login !== false

/** With no LAN login the card is only the certificate step of pairing a phone, so it is named for that. */
export const cardTitle = (lan: PhoneLanInfo): string => (hasLogin(lan) ? LAN_TITLE : `${stepPrefix(lan, 1)}${TRUST_TITLE}`)

/** The first line: whether a LAN login exists, which is the one thing that opens the server to the network. */
export function loginLine(lan: PhoneLanInfo): string {
  if (lan.lan_login === true) return 'Phones and laptops on the network sign in with the username and password.'
  if (lan.lan_login === false) return 'The phone needs this certificate before the app can connect. No LAN login is set, so the Ops Center itself opens on this Mac only.'
  return 'Whether a LAN login is set is not known.'
}

/** The https line: on with the name and the certificate expiry, off with the command to run, or not known. */
export function httpsLine(lan: PhoneLanInfo): string {
  if (lan.https === true) {
    const name = lan.dns ? ` (${lan.dns})` : ''
    return `https is on${name}. Plain http only redirects. Server certificate valid until ${lan.server_expires ?? 'unknown'}.`
  }
  if (lan.https === false) return LAN_HTTPS_OFF
  return 'Whether https is on is not known.'
}

/** The steps of the trust card, one per line. With no LAN login there is nothing to sign in to, so the steps end at trusting the certificate. The trust QR is the same link for each address, so the phone picks the one it can reach. */
export function trustSteps(lan: PhoneLanInfo): string[] {
  const scan =
    'Scan the code for the address the phone can reach (the phone must be on a network that routes to it) and install the certificate. The page has steps for iPhone and Android.'
  const steps = hasLogin(lan)
    ? [scan, `Open ${lan.targets.map((t) => t.open_url).join(' or ')} on the phone and sign in as the LAN user.`, 'Tick Trust this device. It then shows in the list below.']
    : [
        'Put the phone on a network that reaches this Mac, point its Camera at the code and open the link.',
        'On that page tap Download the authority certificate, then Allow.',
        'On iPhone open Settings, General, VPN & Device Management, tap the downloaded profile, then Install.',
        'Then open Settings, General, About, Certificate Trust Settings and turn the certificate on. The app cannot connect until this is on.',
        'On Android follow the Android steps on the page.',
      ]
  if (lan.ca_fingerprint) steps.push(`Fingerprint to compare on the phone (SHA-256 of the certificate): ${lan.ca_fingerprint}`)
  if (lan.named_trust_url) steps.push(`Link by name, for a phone that resolves it: ${lan.named_trust_url}`)
  return steps
}

/** The trust section shows only when https is on and there is an address to trust on. */
export function showTrust(lan: PhoneLanInfo): boolean {
  return lan.https === true && lan.targets.length > 0
}
