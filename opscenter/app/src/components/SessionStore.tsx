// Session database (Platform, Host and access): how big the agent runtime's session database is, how fast it grows, what a compaction
// gives back, what is using it, and one button that compacts it. A compaction stops the runtime until it ends, so the confirm lists what
// stops and for how long. The server decides whether it is possible, this page only shows its reason (lib/sessionStoreSlot.ts).
import { Alert, Button, Card, CardHead, Pill, Skeleton, useConfirm } from '@kit'
import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { relTime } from '../lib/data'
import { postSessionStoreCompact, useSessionStore } from '../lib/sessionStoreData'
import { fmtBytes, fmtDuration, growthLine, lastLine, runSeconds, stopLines, storeTone } from '../lib/sessionStoreSlot'
import { stamp } from '../lib/time'
import { KeyValues } from '../pages/infra/parts'
import { LoadError } from './StateBlocks'

export default function SessionStore() {
  const { data, error, refresh, mutate } = useSessionStore()
  const { confirm: ask, dialog } = useConfirm()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const working = !!(data?.running || data?.started)
  // Poll every 3 s while a compaction runs, so the size and the phase show as they happen.
  useEffect(() => {
    if (!working) return
    const id = window.setInterval(refresh, 3_000)
    return () => window.clearInterval(id)
  }, [working, refresh])
  if (!data) return error ? <LoadError title="The session database did not load" error={error} /> : <Skeleton variant="card" label="Loading the session database" />

  const { tone, word } = storeTone(data)
  const pill = (
    <Pill tone={tone} dot>
      {word}
    </Pill>
  )
  if (data.error) {
    return (
      <Card tone="amber">
        <CardHead title="Session database" subtitle={data.label} controls={pill} />
        <p>Status unreadable: {data.error}</p>
      </Card>
    )
  }

  const secs = runSeconds(data)
  const took = secs === null ? data.estimate?.note || 'Not measured yet' : `${fmtDuration(secs)}${data.estimate?.basis ? ` (${data.estimate.basis})` : ''}`
  const compact = async () => {
    const [first, ...rest] = stopLines(data)
    const ok = await ask({
      title: 'Compact the session database now?',
      body: (
        <>
          <p>{first}</p>
          {rest.length > 0 && (
            <ul>
              {rest.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
          )}
          <p>The agent runtime stops and stays down until the compaction ends, then starts again. Expected time: {took}.</p>
        </>
      ),
      confirmLabel: 'Compact now',
      danger: true,
    })
    if (!ok) return
    setBusy(true)
    setErr('')
    try {
      const d = await postSessionStoreCompact()
      mutate(() => d)
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const rows: [string, ReactNode][] = [
    ['Size now', `${fmtBytes(data.db_bytes)}${data.wal_bytes ? `, plus ${fmtBytes(data.wal_bytes)} write-ahead log` : ''}`],
    ['Trend', growthLine(data)],
    ['Free disk', `${fmtBytes(data.free_bytes)}, a compaction needs ${fmtBytes(data.need_bytes)}`],
    ...(data.layout_note ? [['Layout', data.layout_note] as [string, ReactNode]] : []),
    ['Expected return', [data.expected?.bytes == null ? '' : `${fmtBytes(data.expected.bytes)}.`, data.expected?.note].filter(Boolean).join(' ') || 'unknown'],
    ['In use right now', data.busy ? (data.busy.length ? data.busy.map((b) => `${b.kind}: ${b.label}`).join(', ') : 'Nothing') : 'Unknown'],
    ['Expected time', took],
    ['Last compaction', data.last ? `${stamp(data.last.at)} (${relTime(data.last.at)}): ${lastLine(data.last)}` : 'Never run from here'],
  ]
  const reason = data.can_compact ? undefined : data.disabled_reason || 'Not possible right now'
  return (
    <Card tone={tone === 'danger' ? 'red' : tone === 'warning' ? 'amber' : undefined}>
      {dialog}
      <CardHead title="Session database" subtitle={data.label} controls={pill} />
      {data.running && (
        <p>
          {data.running.label || 'Compacting'}. Started {relTime(data.running.since)}.
        </p>
      )}
      {(data.warnings ?? []).map((w) => (
        <Alert key={w.kind} tone="warning" title={w.text} />
      ))}
      <KeyValues rows={rows} />
      {err && (
        <Alert tone="danger" title="The compaction did not start">
          {err}
        </Alert>
      )}
      <div className="infra-area-foot hermes-actions">
        <Button size="sm" variant="danger" loading={busy} disabled={busy || !!reason} disabledReason={reason} onClick={compact}>
          Compact now
        </Button>
      </div>
    </Card>
  )
}
