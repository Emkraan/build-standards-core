// Alerts: what my scheduled jobs reported or where they failed. These jobs used to ping chat
// (stopped 2026-10-16, one daily sitrep goes there now). A report clears itself 48 hours after
// the run and needs no acknowledgement. Only a failure does, and only failures count in the badge. A job whose latest run failed stays here and has a high
// item on Now until a later run succeeds (alerts.py raises and closes it on the data refresh).
// Same day-grouped disclosure log as Completed (cmp- recipe in Action.css).
import { Badge, Button, IconChevronRight, Skeleton, Toolbar, useToast } from '@kit'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { EmptyState } from '../components/ds/EmptyState'
import { Panel } from '../components/ds/Panel'
import { Section } from '../components/ds/Section'
import { Segmented, type SegOption } from '../components/ds/Segmented'
import { StatRow, StatTile } from '../components/ds/StatTile'
import { StatusPill } from '../components/ds/StatusPill'
import { Markdown } from '../components/Markdown'
import { LoadError } from '../components/StateBlocks'
import type { OpsAlert } from '../lib/data'
import { postAlertsAck, useAlerts, useBadges, useNow } from '../lib/data'

type View = 'new' | 'reports' | 'acked'

const dayKey = (iso: string) => new Date(iso).toLocaleDateString('en-CA')
const dayLabel = (key: string) => {
  const today = new Date().toLocaleDateString('en-CA')
  const y = new Date(Date.now() - 86_400_000).toLocaleDateString('en-CA')
  if (key === today) return 'Today'
  if (key === y) return 'Yesterday'
  return new Date(`${key}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })
}
const timeOf = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })

function inHours(iso: string, now: number) {
  const h = Math.max(0, Math.round((Date.parse(iso) - now) / 3_600_000))
  return h < 1 ? 'within the hour' : h === 1 ? 'in 1 hour' : `in ${h} hours`
}

function kindTag(a: OpsAlert): { status: string; label: string } {
  if (a.open) return { status: 'failing', label: 'Failing' }
  if (a.kind === 'failure') return { status: 'needs me', label: 'Failed' }
  return { status: 'active', label: 'Report' }
}

export default function Alerts() {
  const { data, error, mutate } = useAlerts()
  const badges = useBadges()
  const { toast } = useToast()
  const navigate = useNavigate()
  const now = useNow(60_000)
  const [view, setView] = useState<View>('new')
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const [busy, setBusy] = useState(false)

  const all = data?.alerts || []
  // Only a failure needs an acknowledgement. A report is information that clears itself in 48 hours.
  const fresh = all.filter((a) => a.needs_ack && !a.acked)
  const reports = all.filter((a) => !a.needs_ack)
  const acked = all.filter((a) => a.needs_ack && a.acked)
  const rows = view === 'new' ? fresh : view === 'reports' ? reports : acked

  const groups: [string, OpsAlert[]][] = []
  for (const a of rows) {
    const k = dayKey(a.at)
    const g = groups[groups.length - 1]
    if (g && g[0] === k) g[1].push(a)
    else groups.push([k, [a]])
  }

  const send = (ids: string[], act: 'ack' | 'unack') => {
    if (!ids.length) return
    setBusy(true)
    const stamp = new Date().toISOString()
    mutate((d) => ({ ...d, alerts: d.alerts.map((a) => (ids.includes(a.id) ? { ...a, acked: act === 'ack' ? stamp : null } : a)) }))
    postAlertsAck(ids, act)
      .then((d) => {
        mutate(() => d)
        badges.mutate((b) => ({ ...b, alerts: d.counts.unacked }))
        if (ids.length > 1) toast('success', `Acknowledged ${ids.length} alerts`)
      })
      .catch((e) => {
        toast('error', act === 'ack' ? 'Could not acknowledge' : 'Could not restore', { description: String(e) })
      })
      .finally(() => {
        setBusy(false)
      })
  }

  const views: SegOption<View>[] = [
    { value: 'new', label: 'Needs ack', count: fresh.length, tip: 'Failures I have not acknowledged. These are the badge count.' },
    {
      value: 'reports',
      label: 'Reports',
      count: reports.length,
      tip: 'Information from my jobs. No acknowledgement needed, each clears itself 48 hours after the run.',
    },
    { value: 'acked', label: 'Acknowledged', count: acked.length, tip: 'Read and acknowledged, still inside the 48 hour window' },
  ]
  const failing = data?.counts.failing || 0

  return (
    <div className="cmp">
      <StatRow>
        <StatTile value={fresh.length} label="Need ack" tone={fresh.length ? 'warning' : undefined} />
        <StatTile value={reports.length} label="Reports" />
        <StatTile value={failing} label="Failing now" tone={failing ? 'danger' : undefined} />
        <StatTile value={data?.sources || 0} label="Jobs watched" />
      </StatRow>

      <Toolbar label="Alerts controls">
        <Segmented label="New or acknowledged" options={views} value={view} onChange={setView} />
        {view === 'new' && fresh.length > 0 && (
          <Button
            size="sm"
            disabledReason={busy ? 'Working on it' : undefined}
            onClick={() =>
              send(
                fresh.map((a) => a.id),
                'ack',
              )
            }
          >
            Acknowledge all
          </Button>
        )}
      </Toolbar>

      {error && !data && <LoadError title="Could not load alerts" error={error} />}
      {!error && !data && <Skeleton variant="lines" count={6} label="Loading alerts" />}
      {data && rows.length === 0 && (
        <Panel>
          <EmptyState
            title={
              view === 'new'
                ? 'Nothing needs an acknowledgement.'
                : view === 'reports'
                  ? 'No reports in the last 48 hours.'
                  : 'Nothing acknowledged in the last 48 hours.'
            }
            body={view === 'new' ? 'No job has failed and left an alert unread.' : undefined}
          />
        </Panel>
      )}

      <div className="cmp-days">
        {groups.map(([k, list]) => (
          <Section key={k} title={dayLabel(k)} count={list.length}>
            <Panel flush className="cmp-day">
              <ul className="cmp-list">
                {list.map((a) => {
                  const isOpen = !!open[a.id]
                  const tag = kindTag(a)
                  return (
                    <li key={a.id} className={`cmp-row${isOpen ? ' is-selected' : ''}`}>
                      <button
                        type="button"
                        className="cmp-main"
                        aria-expanded={isOpen}
                        onClick={() => setOpen((o) => ({ ...o, [a.id]: !o[a.id] }))}
                      >
                        <span className="cmp-time">{timeOf(a.at)}</span>
                        <span className="cmp-pri">
                          <StatusPill status={tag.status} label={tag.label} />
                        </span>
                        <span className="cmp-title">{a.name}</span>
                        {a.count > 1 && <Badge data-tip={`Failed ${a.count} runs in a row`}>x{a.count}</Badge>}
                        <span className="cmp-caret" aria-hidden="true">
                          <IconChevronRight size={14} />
                        </span>
                      </button>
                      {isOpen && (
                        <div className="cmp-detail">
                          {a.fmt === 'md' ? <Markdown body={a.body} /> : <pre className="al-pre">{a.body}</pre>}
                          <p className="cmp-faint">
                            {a.open
                              ? 'Stays here until the next run succeeds. It is a high item on Now.'
                              : a.expires
                                ? `Clears itself ${inHours(a.expires, now)}.`
                                : ''}
                          </p>
                          <div className="cmp-btns">
                            {!a.needs_ack ? null : a.acked ? (
                              <Button size="sm" disabledReason={busy ? 'Working on it' : undefined} onClick={() => send([a.id], 'unack')}>
                                Move back to new
                              </Button>
                            ) : (
                              <Button
                                size="sm"
                                variant="primary"
                                disabledReason={busy ? 'Working on it' : undefined}
                                onClick={() => send([a.id], 'ack')}
                              >
                                Acknowledge
                              </Button>
                            )}
                            {a.open && (
                              <Button size="sm" onClick={() => navigate('/action')}>
                                Open on Now
                              </Button>
                            )}
                          </div>
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>
            </Panel>
          </Section>
        ))}
      </div>
    </div>
  )
}
