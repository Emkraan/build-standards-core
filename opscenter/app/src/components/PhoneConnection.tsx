// The app connection section of Device access (Platform, Host and access, DESIGN.md 12.108): the state of the chat connection and the alert plugin,
// a pairing code per address the phone can reach (a QR shown for 60 seconds and never as text), and a connection test. It exists only when the
// provider has the host connection group, and it answers only on the host itself (a request through a proxy sees the host only note).
import { Alert, Button, Card, CardHead, Pill } from '@kit'
import { useState } from 'react'
import { postPhoneConnect, postPhoneConnectTest, usePhoneConnection } from '../lib/data'
import { alertsLine, chatLine, HOST_ONLY, INSTALL_STEP, REVOKE, STEPS } from '../lib/phoneConnection'
import { usePairQr } from './usePairQr'

export default function PhoneConnection() {
  const { data, error } = usePhoneConnection()
  const { svg, left, show, clear } = usePairQr()
  const [busy, setBusy] = useState('')
  const [address, setAddress] = useState('')
  const [err, setErr] = useState('')
  const [test, setTest] = useState<{ ok: boolean; detail?: string } | null>(null)
  if (!data) return error ? <Alert tone="danger">The app connection section did not load: {error}</Alert> : null
  if (!data.available) return null
  if (data.host_only) {
    return (
      <Card>
        <CardHead title="Mobile app" />
        <p className="infra-muted">{HOST_ONLY}</p>
      </Card>
    )
  }
  if (data.error) return <Alert tone="danger">{data.error}. This is not the same as the app being not set up.</Alert>
  const c = data.connection
  if (!c) return null
  const title = c.name || 'Mobile app'
  if (c.state === 'not_setup') {
    return (
      <Card>
        <CardHead title={title} controls={<Pill tone="neutral">Not set up</Pill>} />
        <p>The app is not set up on this Mac.</p>
        <p className="infra-muted">{INSTALL_STEP}</p>
      </Card>
    )
  }
  const running = c.state === 'running'
  const code = async (a: string) => {
    setBusy(a)
    setErr('')
    try {
      const { link, expires_in } = await postPhoneConnect(a)
      setAddress(a)
      await show(link, expires_in)
    } catch (e) {
      setErr(String(e).replace(/^Error: /, ''))
    } finally {
      setBusy('')
    }
  }
  const check = async () => {
    setBusy('test')
    setErr('')
    try {
      setTest(await postPhoneConnectTest())
    } catch (e) {
      setTest(null)
      setErr(String(e).replace(/^Error: /, ''))
    } finally {
      setBusy('')
    }
  }
  return (
    <Card>
      <CardHead title={title} controls={<Pill tone={running ? 'success' : 'danger'}>{running ? 'Running' : 'Down'}</Pill>} />
      <p>{chatLine(c)}</p>
      <p>Alerts while the app is closed: {alertsLine(c.alerts, c.alerts_plugin)}</p>
      <p className="infra-muted">The phone must trust the Ops Center certificate first, then scan the pairing code.</p>
      <ol className="pair-steps">
        {STEPS.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
      {svg ? (
        <div className="pair-qr">
          <div role="img" aria-label="App connection QR code" className="pair-qr-img" dangerouslySetInnerHTML={{ __html: svg }} />
          <p role="timer">
            pairing on {address}, hides in {left}s
          </p>
          <Button variant="secondary" size="sm" onClick={clear}>
            Hide code now
          </Button>
        </div>
      ) : (
        <div className="pair-actions">
          {c.addresses.map((a) => (
            <Button key={a} loading={busy === a} disabled={!running || busy !== ''} onClick={() => code(a)}>
              Show pairing code for {a}
            </Button>
          ))}
        </div>
      )}
      <div className="pair-actions">
        <Button variant="secondary" size="sm" loading={busy === 'test'} disabled={busy !== ''} onClick={check}>
          Test connection
        </Button>
      </div>
      {test && (
        <Alert tone={test.ok ? 'success' : 'danger'}>
          {test.ok ? 'The app can reach this host from the phone network' : 'The app cannot reach this host from the phone network'}
          {test.detail ? `: ${test.detail}` : '.'}
        </Alert>
      )}
      {err && <Alert tone="danger">{err}</Alert>}
      <p className="infra-muted">{REVOKE}</p>
    </Card>
  )
}
