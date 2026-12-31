import { Button, Card, CardHead, HueTile, IconRefresh, Pill, useConfirm } from '@kit'
import { useState } from 'react'
import { postHostReboot, relTime, useHermesRestart, useNow } from '../lib/data'

// Reboot of the whole host, below the runtime restart card and only when the restart script offers it. It stops this page too,
// so the confirm lists what stops, says what it takes to come back, and needs the typed text the server checks again.
export default function HostRebootCard() {
  const { data, mutate } = useHermesRestart()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const { confirm: ask, dialog } = useConfirm()
  useNow(5_000)
  const r = data?.reboot
  if (!r) return null

  const reboot = async () => {
    const running = data.busy.length
    const stops = [...(running ? [`${running} item${running === 1 ? '' : 's'} running now`] : []), ...(r.stops ?? [])]
    const ok = await ask({
      title: `Reboot ${r.name}?`,
      body: (
        <>
          <p>This stops:</p>
          <ul>
            {stops.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
          {r.after && <p>{r.after}</p>}
          {r.note && <p>{r.note}</p>}
        </>
      ),
      confirmLabel: `Reboot ${r.name}`,
      danger: true,
      requireText: r.confirm_with,
      requireTextLabel: `Type ${r.confirm_with} to confirm`,
    })
    if (!ok) return
    setBusy(true)
    setErr('')
    postHostReboot(r.confirm_with)
      .then((d) => mutate(() => d))
      .catch((e) => setErr(String(e).replace(/^Error: /, '')))
      .finally(() => setBusy(false))
  }

  const waiting = !!r.asked_at && !r.failed
  let line = `Restarts the whole computer, not only the services on it. ${r.after ?? ''}`
  if (r.blocked) line = r.blocked
  else if (r.failed) line = `The last reboot request was refused: ${r.failed}`
  else if (waiting) line = `Reboot asked for ${relTime(r.asked_at)}. If it is still up after a few minutes, an app with unsaved work or an open prompt is holding it.`
  return (
    <Card className="host-reboot" tone={r.failed ? 'red' : r.blocked || waiting ? 'amber' : undefined}>
      <CardHead
        title={`Reboot ${r.name}`}
        subtitle={r.booted ? `up ${relTime(r.booted).replace(' ago', '')}` : undefined}
        icon={
          <HueTile hue="red" size="md">
            <IconRefresh />
          </HueTile>
        }
        controls={
          <Pill tone={r.failed ? 'danger' : r.blocked || waiting ? 'warning' : 'success'} dot>
            {r.failed ? 'refused' : r.blocked ? 'not available' : waiting ? 'asked for' : 'up'}
          </Pill>
        }
      />
      <p className="hermes-line">{line}</p>
      {err && <p className="infra-muted">{err}</p>}
      {!r.blocked && (
        <div className="infra-area-foot hermes-actions">
          <Button size="sm" variant="danger" loading={busy} disabled={busy} onClick={reboot}>
            {`Reboot ${r.name}`}
          </Button>
        </div>
      )}
      {dialog}
    </Card>
  )
}
