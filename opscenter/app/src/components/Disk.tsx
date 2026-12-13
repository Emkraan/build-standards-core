// Disk cleanup (Platform, Host and access, Disk; DESIGN.md 12.134). The last scan of the volume and of each category of
// regenerable waste the consumer's config names, with what the server found eligible. Cleaning is the acting path and follows the
// writer rules: a dry run first (a live read, nothing removed), a typed confirm of the category ids, and the server's read back shown
// as the result. A category the config does not approve for cleaning has no Clean button and says so. A failure keeps the dialog open
// with the server's words. The page exists only when the slot answers (pages/operations/sections.ts), and the client applies no
// rule of its own about what is safe to remove.
import { Alert, Button, Card, CardHead, EmptyState, Pill, Skeleton, useConfirm } from '@kit'
import { useState } from 'react'
import { relTime } from '../lib/data'
import { postDiskClean, postDiskPlan, postDiskScan, useDisk } from '../lib/diskData'
import type { DiskCategory, DiskPressure } from '../lib/diskSlot'
import { canClean, cleanVerdict, confirmText, fmtMb, gateReason, leftover, POLICY_LABEL, pressureOf } from '../lib/diskSlot'
import { StatRow } from './StatRow'
import { LoadError } from './StateBlocks'
import './Disk.css'

const PRESSURE_TONE: Record<DiskPressure, 'success' | 'warning' | 'danger' | 'neutral'> = {
  ok: 'success',
  pressure: 'warning',
  emergency: 'danger',
  unknown: 'neutral',
}
const PRESSURE_WORD: Record<DiskPressure, string> = { ok: 'Normal', pressure: 'Pressure', emergency: 'Emergency', unknown: 'Not scanned' }

export default function Disk() {
  const { data, error, reload, mutate } = useDisk()
  const { confirm: ask, dialog } = useConfirm()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ tone: 'success' | 'danger' | 'warning'; title: string; lines: string[] } | null>(null)
  if (!data) return error ? <LoadError title="Disk did not load" error={error} /> : <Skeleton variant="lines" count={4} label="Loading disk" />

  const scan = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const fresh = await postDiskScan()
      mutate(() => fresh)
    } catch (e) {
      setMsg({ tone: 'danger', title: 'The scan failed', lines: [e instanceof Error ? e.message : String(e)] })
    } finally {
      setBusy(false)
    }
  }

  // Dry run first. Nothing is removed until the typed confirm succeeds and the server's read back says so.
  const clean = async (cat: DiskCategory) => {
    if (!canClean(cat)) return
    const ids = [cat.id]
    setBusy(true)
    setMsg(null)
    try {
      const plan = await postDiskPlan(ids)
      if (plan.results.length === 0) {
        setMsg({ tone: 'warning', title: 'Nothing to remove', lines: [`${cat.label}: the server found no eligible item when it looked again.`] })
        return
      }
      const typed = confirmText(ids)
      const done = await ask({
        title: `Clean ${cat.label}?`,
        body: (
          <>
            <p>
              A dry run found {plan.results.length} item{plan.results.length === 1 ? '' : 's'}, about {fmtMb(plan.results.reduce((a, r) => a + r.mb, 0))}. The server checks each one again right before it removes it.
            </p>
            <ul className="dk-plan">
              {plan.results.slice(0, 12).map((r) => (
                <li key={r.path}>
                  <strong>{r.name}</strong>: {fmtMb(r.mb)}
                </li>
              ))}
              {plan.results.length > 12 && <li>and {plan.results.length - 12} more</li>}
            </ul>
          </>
        ),
        confirmLabel: 'Clean',
        danger: true,
        requireText: typed,
        requireTextLabel: `Type ${typed} to confirm`,
        action: async () => {
          const r = await postDiskClean(ids, typed)
          const verdict = cleanVerdict(r.results)
          const left = leftover(r.after)
          reload()
          if (!verdict.ok) throw new Error(verdict.lines.join(' / '))
          setMsg({
            tone: left.length ? 'warning' : 'success',
            title: left.length ? 'Cleaned, but the read back still finds items' : 'Cleaned and read back',
            lines: [`Freed ${fmtMb(r.freed_mb)}`, ...verdict.lines.slice(0, 6)],
          })
        },
      })
      if (!done) setTimeout(reload, 300)
    } catch (e) {
      setMsg({ tone: 'danger', title: 'Nothing was removed', lines: [e instanceof Error ? e.message : String(e)] })
    } finally {
      setBusy(false)
    }
  }

  const pressure = pressureOf(data)
  const eligibleMb = data.categories.reduce((a, c) => a + (c.eligible_mb || 0), 0)
  return (
    <div className="dk-stack">
      {dialog}
      <p className="dk-lede">
        Regenerable waste on this host, by the categories the configuration names. Cleaning one shows a dry run first, then asks for the category id typed back, and the result below is what the server read back from the disk.
      </p>
      <StatRow
        label="Disk summary"
        stats={[
          { key: 'used', label: 'Used', value: data.disk ? `${data.disk.used_pct}%` : 'n/a', sub: data.disk ? `${data.disk.free_gb} GB free of ${data.disk.total_gb} GB` : 'not scanned' },
          { key: 'state', label: 'Pressure', value: PRESSURE_WORD[pressure], sub: data.pressure_pct != null ? `limits ${data.pressure_pct}% and ${data.emergency_pct}%` : 'no limits sent' },
          { key: 'eligible', label: 'Eligible', value: fmtMb(eligibleMb), sub: `${data.categories.length} categories` },
          { key: 'last', label: 'Last clean', value: data.last_clean ? fmtMb(data.last_clean.freed_mb) : 'none', sub: data.last_clean ? relTime(data.last_clean.at) : 'no clean recorded' },
        ]}
      />
      {msg && (
        <Alert tone={msg.tone} title={msg.title}>
          {msg.lines.join(' / ')}
        </Alert>
      )}
      <div className="dk-actions">
        <Button variant="secondary" size="sm" onClick={() => void scan()} disabled={busy}>
          Scan now
        </Button>
        <Pill tone={PRESSURE_TONE[pressure]}>{PRESSURE_WORD[pressure]}</Pill>
        <span className="dk-meta">{data.checked_utc ? `Scanned ${relTime(data.checked_utc)}` : 'No scan yet'}</span>
      </div>
      {data.categories.length === 0 ? (
        <EmptyState title="No scan yet" body="Press Scan now to measure the categories the configuration names." />
      ) : (
        <Card>
          <CardHead title="Categories" />
          <ul className="dk-list">
            {data.categories.map((c) => {
              const why = gateReason(c)
              return (
                <li key={c.id} className="dk-row">
                  <span className="dk-main">
                    <span className="dk-name">{c.label}</span>
                    <span className="dk-meta">
                      {c.eligible} eligible, {fmtMb(c.eligible_mb)} of {fmtMb(c.total_mb)}. {POLICY_LABEL[c.policy]}. {c.why}
                    </span>
                    {why && <span className="dk-meta">{why}</span>}
                    {c.error && <span className="dk-meta">{c.error}</span>}
                  </span>
                  <span className="dk-actions">
                    <Pill tone={c.error ? 'danger' : c.cleanable ? 'success' : 'neutral'}>{c.error ? 'failed' : c.cleanable ? 'cleanable' : 'scan only'}</Pill>
                    {canClean(c) && (
                      <Button variant="secondary" size="sm" onClick={() => void clean(c)} disabled={busy} aria-label={`Clean ${c.label}`}>
                        Clean
                      </Button>
                    )}
                  </span>
                </li>
              )
            })}
          </ul>
        </Card>
      )}
    </div>
  )
}
