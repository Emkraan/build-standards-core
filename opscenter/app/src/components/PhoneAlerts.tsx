// The alert half of Device access (Platform, Host and access, DESIGN.md 12.109): pair a device for alerts with a QR that shows for 60 seconds and
// never as text, the state of the pairing (waiting, paired, expired, failed, cancelled), the paired devices, a test alert to all of them with its
// delivery result, and Test and Remove for one (each confirmed). The link is held only long enough to draw the QR.
import { Alert, Button, Card, CardHead, useConfirm } from '@kit'
import { useEffect, useRef, useState } from 'react'
import type { PhoneDevice, PhoneStatus } from '../lib/data'
import {
  getPhonePairStatus,
  postPhonePair,
  postPhonePairCancel,
  postPhoneRemove,
  postPhoneTest,
  postPhoneTestAlert,
  relTime,
  usePhoneConnection,
  usePhoneLan,
} from '../lib/data'
import { ALERTS_FIRST, alertsHeading, canPair, HOW_TO_SCAN, type PairPhase, pairedWhen, pairMessage, testAlertMessage } from '../lib/phoneAlerts'
import { stepPrefix } from '../lib/phoneLan'
import { usePairQr } from './usePairQr'

const POLL_MS = 3000
const text = (e: unknown) => String(e).replace(/^Error: /, '')

export default function PhoneAlerts({ devices, status, error, refresh }: { devices: PhoneDevice[]; status: PhoneStatus; error: string | null; refresh: () => void }) {
  const { data: connection } = usePhoneConnection()
  const { data: lanData } = usePhoneLan()
  const step = stepPrefix(lanData?.available ? lanData.lan : null, 3)
  const { confirm, dialog } = useConfirm()
  const { svg, left, show, clear } = usePairQr()
  const [phase, setPhase] = useState<PairPhase>('idle')
  const [detail, setDetail] = useState('')
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const ready = canPair(connection, status)
  const refreshRef = useRef(refresh)
  refreshRef.current = refresh

  // While a pairing waits, ask the provider every 3 seconds. A code that ran out on screen with no answer is expired.
  useEffect(() => {
    if (phase !== 'waiting') return
    const id = window.setInterval(async () => {
      try {
        const got = await getPhonePairStatus()
        if (got.state === 'paired' || got.state === 'failed' || got.state === 'expired' || got.state === 'cancelled') {
          setDetail(got.detail ?? '')
          setPhase(got.state)
          clear()
          if (got.state === 'paired') refreshRef.current()
        }
      } catch {
        // A read that fails is tried again on the next beat. The code still runs out on screen.
      }
    }, POLL_MS)
    return () => window.clearInterval(id)
  }, [phase, clear])
  useEffect(() => {
    if (phase === 'waiting' && !svg) setPhase('expired')
  }, [phase, svg])

  const pair = async () => {
    setBusy('pair')
    setMsg('')
    setDetail('')
    try {
      const { link, expires_in } = await postPhonePair()
      await show(link, expires_in)
      setPhase('waiting')
    } catch (e) {
      setPhase('failed')
      setDetail(text(e))
    } finally {
      setBusy('')
    }
  }
  const cancel = async () => {
    setBusy('cancel')
    try {
      await postPhonePairCancel()
      clear()
      setPhase('cancelled')
    } catch (e) {
      setMsg(text(e))
    } finally {
      setBusy('')
    }
  }
  const testAll = async () => {
    const ok = await confirm({
      title: `Send a test alert to ${devices.length === 1 ? '1 device' : `${devices.length} devices`}?`,
      body: 'Each paired device gets one notification now.',
      confirmLabel: 'Send test alert',
    })
    if (!ok) return
    setBusy('alert')
    try {
      setMsg(testAlertMessage(await postPhoneTestAlert(), devices))
    } catch (e) {
      setMsg(text(e))
    } finally {
      setBusy('')
    }
  }
  const run = async (what: 'test' | 'remove', id: string, name: string) => {
    const ok = await confirm({
      title: what === 'test' ? `Send a test notification to ${name}?` : `Remove ${name}?`,
      body: what === 'test' ? 'The device gets one notification now.' : 'The device stops getting alerts and must be paired again.',
      confirmLabel: what === 'test' ? 'Send test' : 'Remove',
      danger: what === 'remove',
    })
    if (!ok) return
    try {
      const r = what === 'test' ? await postPhoneTest(id) : await postPhoneRemove(id)
      setMsg(r.ok ? (what === 'test' ? 'Test notification sent.' : 'Device removed.') : 'The provider reported a failure.')
      refresh()
    } catch (e) {
      setMsg(text(e))
    }
  }
  const note = pairMessage(phase, detail)
  return (
    <Card>
      <CardHead title={`${step}${alertsHeading(devices.length, error)}`} />
      <p className="infra-muted">The push relay can see that a push happened and when. A code is never written out as text, logged or kept.</p>
      {devices.length === 0 ? (
        <p className="infra-muted">No device is paired.</p>
      ) : (
        <ul className="pair-devices">
          {devices.map((d) => (
            <li key={d.id}>
              <span>
                <strong>{d.name || d.id}</strong>
                {d.kind ? <span className="infra-muted"> [{d.kind}]</span> : null}
                <span className="infra-muted">
                  {d.paired_at ? ` ${pairedWhen(d.paired_at, relTime)}` : ''}
                  {d.last_seen ? `, last seen ${relTime(d.last_seen)}` : ''}
                </span>
              </span>
              <span className="pair-actions">
                <Button size="sm" variant="secondary" onClick={() => run('test', d.id, d.name || d.id)}>
                  Test notification
                </Button>
                <Button size="sm" variant="ghost" onClick={() => run('remove', d.id, d.name || d.id)}>
                  Remove
                </Button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {svg && (
        <div className="pair-qr">
          <div role="img" aria-label="Alerts pairing QR code" className="pair-qr-img" dangerouslySetInnerHTML={{ __html: svg }} />
          <p role="timer">Alerts pairing code, hides in {left}s</p>
          <p className="infra-muted">{HOW_TO_SCAN(left, connection?.available ? connection.connection?.name : null)}</p>
        </div>
      )}
      {step && !svg && devices.length === 0 && <p>{ALERTS_FIRST(connection?.available ? connection.connection?.name : null)}</p>}
      <div className="pair-actions">
        <Button loading={busy === 'pair'} disabled={!ready || busy !== ''} onClick={pair}>
          {phase === 'waiting' ? 'New pairing code' : 'Pair a device for alerts'}
        </Button>
        {(phase === 'waiting' || svg) && (
          <Button variant="secondary" loading={busy === 'cancel'} disabled={busy !== ''} onClick={cancel}>
            Cancel pairing
          </Button>
        )}
        {devices.length > 0 && (
          <Button variant="secondary" loading={busy === 'alert'} disabled={busy !== ''} onClick={testAll}>
            Send a test alert
          </Button>
        )}
      </div>
      {!ready && <p className="infra-muted">Pairing is off until the push plugin is installed, enabled and at the pinned version.</p>}
      {note && (
        <Alert tone={phase === 'paired' ? 'success' : phase === 'failed' ? 'danger' : 'info'} role="status">
          {note}
        </Alert>
      )}
      {msg && <p role="status">{msg}</p>}
      {dialog}
    </Card>
  )
}
