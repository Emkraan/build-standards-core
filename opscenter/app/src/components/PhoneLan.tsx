// The LAN sign in card of Device access (Platform, Host and access, DESIGN.md 12.110): whether the console answers the network, whether https is on, and a trust QR per
// address so a phone can install the certificate. It exists only when the provider has the lan group, and from a proxied request it shows the host only note.
// It draws facts. The password, the cookie and every decision stay in the consumer (standards/local-ops-app.md section 22).
import { Alert, Card, CardHead } from '@kit'
import { usePhoneLan } from '../lib/data'
import { httpsLine, LAN_HOST_ONLY, LAN_LIMITS, LAN_TITLE, loginLine, showTrust, trustSteps } from '../lib/phoneLan'
import TrustQr from './TrustQr'

export default function PhoneLan() {
  const { data, error } = usePhoneLan()
  if (!data) return error ? <Alert tone="danger">The LAN sign in section did not load: {error}</Alert> : null
  if (!data.available) return null
  if (data.host_only) {
    return (
      <Card>
        <CardHead title={LAN_TITLE} />
        <p className="infra-muted">{LAN_HOST_ONLY}</p>
      </Card>
    )
  }
  if (data.error) return <Alert tone="danger">{data.error}. This is not the same as LAN sign in being off.</Alert>
  const lan = data.lan
  if (!lan) return null
  return (
    <Card>
      <CardHead
        title={LAN_TITLE}
        controls={
          lan.open_url ? (
            <a className="btn btn-secondary btn-sm" href={lan.open_url}>
              Open {lan.https === true ? 'https' : 'http'} address
            </a>
          ) : undefined
        }
      />
      <p>{loginLine(lan)}</p>
      <p>{httpsLine(lan)}</p>
      {showTrust(lan) && (
        <div className="trust-block">
          <div className="trust-qrs">
            {lan.targets.map((t) => (
              <TrustQr key={t.host} value={t.trust_url} label={`Trust page on ${t.host}`} />
            ))}
          </div>
          <ol className="pair-steps">
            {trustSteps(lan).map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
        </div>
      )}
      <p className="infra-muted">{LAN_LIMITS}</p>
    </Card>
  )
}
