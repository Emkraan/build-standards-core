// Pairing and alerts (Platform, Host and access, Device access; standards/hermes-api-access.md sections 5 and 6): status of the API path,
// the LAN sign in card (PhoneLan), the trusted devices card (PhoneTrusted), the app connection card (PhoneConnection), the alert pairing card with the paired devices (PhoneAlerts), and the setup steps while no phone
// provider is configured.
import { Alert, Card, CardHead, EmptyState, Pill, Skeleton } from '@kit'
import type { PhoneStatus } from '../lib/data'
import { usePhoneAccess, usePhoneConnection, usePhoneLan, usePhoneTrusted } from '../lib/data'
import { INSTALL_STEP } from '../lib/phoneConnection'
import { LAN_HOST_ONLY } from '../lib/phoneLan'
import PhoneAlerts from './PhoneAlerts'
import PhoneConnection from './PhoneConnection'
import PhoneLan from './PhoneLan'
import PhoneTrusted from './PhoneTrusted'

const CHECKS: { key: keyof PhoneStatus; label: string }[] = [
  { key: 'api_reachable', label: 'API server reachable' },
  { key: 'edge_covers_host', label: 'Edge certificate covers the host' },
  { key: 'plugin_pinned', label: 'Push plugin is pinned' },
  { key: 'plugin_matches_pin', label: 'Installed plugin matches the pin' },
  { key: 'only_api_connected', label: 'Only the API server is connected' },
]

export const SETUP_STEPS = [
  INSTALL_STEP,
  'Stage the API server key once and create the private certificate authority and the edge certificate (hermes/api-access-setup.md).',
  'Set OPSCENTER_PHONE_PROVIDER to a provider file for the plugin (opscenter/DESIGN.md 12.77), then reload this page.',
]

function Status({ status }: { status: PhoneStatus }) {
  return (
    <Card>
      <CardHead title="Status" />
      <ul className="pair-checks">
        {CHECKS.map((c) => {
          const v = status[c.key]
          return (
            <li key={c.key}>
              <span>{c.label}</span>
              <Pill tone={v === true ? 'success' : v === false ? 'danger' : 'neutral'}>{v === true ? 'OK' : v === false ? 'Not OK' : 'Unknown'}</Pill>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

/** True when any answer came through a proxy, which is a LAN client: the page then shows the one host only note and nothing else (section 22 of the ops center standard, rule 6). */
function useHostOnly(base: boolean | undefined): boolean {
  const lan = usePhoneLan().data
  const trusted = usePhoneTrusted().data
  const conn = usePhoneConnection().data
  return base === true || [lan, trusted, conn].some((d) => d?.available === true && d.host_only)
}

export default function PhoneAccess() {
  const { data, error, refresh } = usePhoneAccess()
  const hostOnly = useHostOnly(data && data.configured ? data.host_only : undefined)
  if (!data) return error ? <Alert tone="danger">The phone access page did not load: {error}</Alert> : <Skeleton variant="lines" count={4} label="Loading device access" />
  if (!data.configured) {
    return (
      <EmptyState
        title="Device pairing is not set up"
        body="No push plugin is connected to this ops center yet."
        action={
          <ol className="pair-steps">
            {SETUP_STEPS.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
        }
      />
    )
  }
  if (hostOnly) return <Alert tone="info">{LAN_HOST_ONLY}</Alert>
  return (
    <div className="infra-stack">
      {data.error && <Alert tone="danger">{data.error}. This is not the same as nothing being paired.</Alert>}
      <PhoneLan />
      <PhoneTrusted />
      <PhoneConnection />
      <Status status={data.status} />
      <PhoneAlerts devices={data.devices} status={data.status} error={data.error} refresh={refresh} />
    </div>
  )
}
