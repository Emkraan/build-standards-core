import { DOCS_NAME } from '../lib/config'
import { safeHref } from '../lib/extensions'
import type { SegmentedOption, StatusTone } from '@kit'
import {
  Button,
  Card,
  EmptyState,
  IconSearch,
  Input,
  Modal,
  ModalSection,
  Pill,
  Segmented,
  Skeleton,
  Toolbar,
  useConfirm,
  useToast,
} from '@kit'
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useCopyDialog } from '../components/CopyDialog'
import { HubHeader } from '../components/HubHeader'
import { Markdown } from '../components/Markdown'
import { FollowUpModal } from '../components/PlanFollowUp'
import { LoadError } from '../components/StateBlocks'
import type {
  PlanChoice,
  PlanCollision,
  PlanFreshness,
  PlanItem,
  PlanProject,
  PlanReview,
  PlanSimilar,
  PlanTrashRow,
  PlanTwin,
  PlanUntracked,
  PlanUntrackedRow,
  TackleSession,
} from '../lib/data'
import {
  fetchPlanFile,
  hermesSessionUrl,
  PlanCollisionError,
  postPlanArchive,
  postPlanCreate,
  postPlanDelete,
  postPlanDismiss,
  postPlanFollowUp,
  postPlanRestore,
  postPlanUndelete,
  usePlans,
  useRuntimeCaps,
  useTackleSessions,
} from '../lib/data'
import { pickerOn } from '../lib/runtimeCaps'
import { stamp } from '../lib/time'
import './Plans.css'

// Plans: what we are actively building and the plans behind it, read live from state/plans.
//   Projects: one card per projects/<slug>/ folder, driven by its tracker.md front matter (status,
//             summary, next step, tickets) and its Next steps checkboxes, plus the project's documents.
//   Library:  standalone plans in SBAR form (library/*.md).
//   Archive:  finished or dropped work. Archive and Restore move files. A name already taken at the
//             destination asks Replace or Keep both. Delete moves a plan to Recently deleted, kept 30 days
//             and restorable from the same tab.
// Messages are not tracked at all: they go straight to Teams, Outlook or the chat. The file format
// lives in state/plans/.format.md.

// Strip a leading --- front matter block. The reader shows those keys as its own header instead.
function stripFront(text: string): string {
  const lines = text.split('\n')
  if (lines[0]?.trim() !== '---') return text
  const end = lines.findIndex((l, i) => i > 0 && l.trim() === '---')
  if (end < 0 || end > 80) return text
  return lines.slice(end + 1).join('\n')
}

type View = 'projects' | 'library' | 'archive'
const VIEWS: View[] = ['projects', 'library', 'archive']

const STATUS_TONE: Record<string, StatusTone> = {
  active: 'info',
  'in-progress': 'info',
  approved: 'success',
  current: 'neutral',
  proposed: 'accent',
  paused: 'warning',
  parked: 'neutral',
  done: 'success',
}
const statusLabel = (s: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1).replace(/-/g, ' ') : '')

const fmtDay = (ymd: string) => {
  const d = new Date(`${ymd}T12:00:00`)
  if (Number.isNaN(d.getTime())) return ymd
  const now = new Date()
  const days = Math.round(
    (new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() -
      new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) /
      86400000,
  )
  if (days === 0) return 'today'
  if (days === 1) return 'yesterday'
  if (days > 1 && days < 7) return `${days} days ago`
  return d.toLocaleDateString(
    [],
    d.getFullYear() === now.getFullYear() ? { month: 'short', day: 'numeric' } : { month: 'short', day: 'numeric', year: 'numeric' },
  )
}

function StatusPill({ status }: { status: string }) {
  return (
    <Pill tone={STATUS_TONE[status] || 'neutral'} dot>
      {statusLabel(status)}
    </Pill>
  )
}

// A tracker summary is a status paragraph that can run past a page. Five lines show, the rest opens in place.
function Summary({ text }: { text: string }) {
  const [more, setMore] = useState(false)
  const long = text.length > 420
  return (
    <>
      <p className="pl-summary" data-clamped={long && !more ? '' : undefined}>
        {text}
      </p>
      {long && (
        <button type="button" className="pl-more" aria-expanded={more} onClick={() => setMore((m) => !m)}>
          {more ? 'Show less' : 'Show more'}
        </button>
      )}
    </>
  )
}

// The server's label for a doc is the default documentation home, the page shows the consumer's name for it.
const typeLabel = (d: { type: string; type_label: string }) => (d.type === 'doc' ? DOCS_NAME : d.type_label)

function Tickets({ d }: { d: PlanItem }) {
  if (!d.tickets.length) return null
  return (
    <span className="pl-tix">
      {d.tickets.map((k) => {
        const st = d.ticket_status[k]
        return (
          <a
            key={k}
            className={`pl-tix-link${st?.done ? ' is-done' : ''}`}
            href={`https://atlassian_host/browse/${k}`}
            target="_blank"
            rel="noreferrer noopener"
            data-tip={st ? `${k}: ${st.status}` : k}
            onClick={(e) => e.stopPropagation()}
          >
            {k}
          </a>
        )
      })}
    </span>
  )
}

// ---- reader: one document in a sheet, relative .md links open the sibling in place ----
function Reader({
  d,
  onOpenRel,
  onMove,
  onDelete,
}: {
  d: PlanItem
  onOpenRel: (id: string) => void
  onMove: (target: { id: string; version: string; name: string }, restore: boolean) => Promise<void>
  onDelete: (target: { id: string; version: string; name: string }) => Promise<void>
}) {
  const [text, setText] = useState<string | null | undefined>(undefined)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  const { showCopy, dialog: copyDialog } = useCopyDialog()

  useEffect(() => {
    let live = true
    setText(undefined)
    setErr('')
    fetchPlanFile(d.id, d.version)
      .then((r) => live && setText(r.text))
      .catch((e) => live && setErr(e instanceof Error ? e.message : String(e)))
    return () => {
      live = false
    }
  }, [d.id, d.version])

  const copyPath = async () => {
    try {
      await navigator.clipboard.writeText(d.path)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      showCopy('Copy the file path', d.path)
    }
  }
  const move = async () => {
    setBusy(true)
    setErr('')
    try {
      await onMove({ id: d.id, version: d.version, name: d.title }, d.archived)
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const openRel = (href: string) => {
    const base = d.id.split('/').slice(0, -1)
    for (const part of href.split('/')) {
      if (part === '..') base.pop()
      else if (part && part !== '.') base.push(part)
    }
    onOpenRel(base.join('/'))
  }

  return (
    <>
      <div className="pl-r-head">
        <div className="pl-r-meta">
          <Pill tone="neutral">{typeLabel(d)}</Pill>
          <StatusPill status={d.status} />
          <span className="pl-faint">Updated {fmtDay(d.updated)}</span>
          {d.owner && <span className="pl-faint">Owner {d.owner}</span>}
          <Tickets d={d} />
        </div>
        <div className="pl-btns">
          <Button size="sm" variant="ghost" onClick={copyPath}>
            {copied ? 'Copied' : 'Copy path'}
          </Button>
          {d.name !== 'tracker.md' && (
            <Button
              size="sm"
              variant="secondary"
              loading={busy}
              onClick={move}
              data-tip={d.archived ? 'Moves it back where it came from' : 'Moves it to state/plans/archive/'}
            >
              {d.archived ? 'Restore' : 'Archive'}
            </Button>
          )}
          {d.name !== 'tracker.md' && (
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() => void onDelete({ id: d.id, version: d.version, name: d.title })}
              data-tip="Moves it to Recently deleted. It stays there 30 days."
            >
              Delete
            </Button>
          )}
        </div>
        {err && (
          <p className="pl-err" role="alert">
            {err}
          </p>
        )}
      </div>
      {d.summary && (
        <ModalSection title="Summary">
          <p className="pl-summary">{d.summary}</p>
          {d.next && (
            <p className="pl-next" style={{ marginTop: 'var(--space-3)' }}>
              <b>Next</b>
              {d.next}
            </p>
          )}
        </ModalSection>
      )}
      <ModalSection title="Document">
        {text === undefined && !err ? (
          <Skeleton variant="lines" count={10} label="Loading the document" />
        ) : text === null ? (
          <EmptyState compact title="Too large to preview" body="Copy the path and open it in an editor." />
        ) : (
          <Markdown body={stripFront(text || '')} onLink={openRel} />
        )}
      </ModalSection>
      {copyDialog}
    </>
  )
}

// ---- freshness: work that landed after the tracker was last updated ----
const EVENT_VERB: Record<string, string> = { merged: 'merged', opened: 'opened', status: 'moved' }

function FreshPill({ f }: { f?: PlanFreshness }) {
  if (!f) return null
  if (f.state === 'error')
    return (
      <Pill tone="neutral" data-tip={`Could not check PRs and tickets: ${f.errors[0] || 'read failed'}`}>
        Check failed
      </Pill>
    )
  if (!f.behind) return null
  const tip = f.events.map((e) => `${e.ref} ${EVENT_VERB[e.kind] || e.kind} ${fmtDay(e.day)}`).join(', ')
  return (
    <Pill tone="warning" dot data-tip={`Work landed after this tracker was updated: ${tip}`}>
      Behind
    </Pill>
  )
}

// The two stale shapes the Behind check cannot see, and the two states a reconcile job's state file adds.
function ReviewPill({ r }: { r?: PlanReview }) {
  if (!r) return null
  if (r.stuck)
    return (
      <Pill
        tone="danger"
        dot
        data-tip={`${r.stuck.reasons.join('. ')}. It was handed over ${r.stuck.handoffs} times and is stale, so nothing automatic moves it now.`}
      >
        Stuck
      </Pill>
    )
  if (r.waiting)
    return (
      <Pill
        tone="neutral"
        data-tip={`Every ticket is Closed and ${r.waiting.open_steps} step${r.waiting.open_steps === 1 ? ' is' : 's are'} still open, and the tracker was written recently. What is left waits on something outside the tracker. It turns Stuck if nobody writes it for 2 days.`}
      >
        Waiting
      </Pill>
    )
  if (r.closed_out)
    return (
      <Pill
        tone="warning"
        dot
        data-tip={`Every ticket on this tracker is Closed but ${r.open_steps} step${r.open_steps === 1 ? ' is' : 's are'} still open.`}
      >
        All tickets closed
      </Pill>
    )
  if (r.quiet_days > 0)
    return (
      <Pill tone="neutral" data-tip={`Nobody has verified this tracker against live for ${r.quiet_days} days.`}>
        Quiet {r.quiet_days} days
      </Pill>
    )
  return null
}

function FreshLine({ f }: { f?: PlanFreshness }) {
  if (!f?.behind) return null
  return (
    <p className="pl-behind">
      <b>Since the tracker</b>
      {f.events.map((e, i) => (
        <span key={`${e.ref}-${e.kind}`}>
          {i > 0 && ', '}
          <a href={e.url} target="_blank" rel="noreferrer noopener" data-tip={e.title} onClick={(ev) => ev.stopPropagation()}>
            {e.ref}
          </a>{' '}
          {EVENT_VERB[e.kind] || e.kind} {fmtDay(e.day)}
        </span>
      ))}
    </p>
  )
}

// ---- the two shapes that made Archive fail and hid real duplication ----
function DupePills({ twin, similar }: { twin?: PlanTwin | null; similar?: PlanSimilar[] }) {
  return (
    <>
      {twin && (
        <Pill
          tone="warning"
          dot
          data-tip={
            twin.where === 'archive'
              ? `A plan with the same name is in the archive (${twin.title}, updated ${fmtDay(twin.updated)}). Archiving this one asks whether to replace it or keep both.`
              : `A plan with the same name is live (${twin.title}, updated ${fmtDay(twin.updated)}). Restoring this one asks whether to replace it or keep both.`
          }
        >
          {twin.where === 'archive' ? 'Also archived' : 'Also live'}
        </Pill>
      )}
      {similar && similar.length > 0 && (
        <Pill
          tone="neutral"
          data-tip={`Reads like ${similar.map((x) => `${x.slug} (${x.reason})`).join(', ')}. Delete or archive the one you no longer need.`}
        >
          Possible duplicate
        </Pill>
      )}
    </>
  )
}

// ---- project card ----
const DOC_CAP = 3 // a build with ten documents buried its own status, the rest open from "more"
function ProjectCard({
  p,
  onOpen,
  onArchive,
  onDelete,
  onFollowUp,
  followBusy,
  session,
}: {
  p: PlanProject
  onOpen: (id: string) => void
  onArchive: () => void
  onDelete: () => void
  onFollowUp: () => void
  followBusy: boolean
  session?: TackleSession
}) {
  const t = p.tracker
  const prog = t?.progress
  const pct = prog && prog.total ? Math.round((prog.done / prog.total) * 100) : 0
  const [allDocs, setAllDocs] = useState(false)
  const shownDocs = allDocs ? p.docs : p.docs.slice(0, DOC_CAP)
  return (
    <Card>
      <div className="pl-proj">
        <div className="pl-proj-top">
          {t ? (
            <button type="button" className="pl-proj-title" onClick={() => onOpen(t.id)}>
              {p.title}
            </button>
          ) : (
            <span className="pl-proj-title">{p.title}</span>
          )}
          <span className="pl-proj-pills">
            <DupePills twin={p.twin} similar={p.similar} />
            <FreshPill f={p.freshness} />
            <ReviewPill r={p.review} />
            <StatusPill status={p.status} />
          </span>
        </div>
        {t && <Tickets d={t} />}
        {t?.summary ? (
          <Summary text={t.summary} />
        ) : (
          !t && <p className="pl-faint">No tracker.md yet in this project folder.</p>
        )}
        {t?.next && (
          <p className="pl-next">
            <b>Next</b>
            {t.next}
          </p>
        )}
        <FreshLine f={p.freshness} />
        {prog && prog.total > 0 && (
          <div className="pl-progress" aria-label={`${prog.done} of ${prog.total} steps done`}>
            <div className="pl-bar">
              <span style={{ width: `${pct}%` }} />
            </div>
            <span>
              {prog.done} of {prog.total} steps
            </span>
          </div>
        )}
        {p.docs.length > 0 && (
          <ul className="pl-docs" aria-label="Documents">
            {shownDocs.map((d) => (
              <li key={d.id}>
                <button type="button" className="pl-doc" onClick={() => onOpen(d.id)} data-tip={d.summary || d.name}>
                  <span className="pl-doc-type">{typeLabel(d)}</span>
                  {d.title}
                </button>
              </li>
            ))}
            {p.docs.length > DOC_CAP && (
              <li>
                <button type="button" className="pl-doc pl-doc-more" onClick={() => setAllDocs((v) => !v)}>
                  {allDocs ? 'Show fewer' : `${p.docs.length - DOC_CAP} more`}
                </button>
              </li>
            )}
          </ul>
        )}
        <div className="pl-proj-foot">
          <span className="pl-faint">Updated {fmtDay(p.updated)}</span>
          <span style={{ display: 'flex', gap: 'var(--space-2)' }}>
            {t && (
              <Button size="sm" variant="primary" onClick={() => onOpen(t.id)}>
                Open tracker
              </Button>
            )}
            {session?.live && session.session_id ? (
              <a className="pl-doc" href={hermesSessionUrl(session.session_id)} data-tip="Open the Follow up session">
                Open session
              </a>
            ) : (
              <Button
                size="sm"
                variant="ghost"
                loading={followBusy}
                onClick={onFollowUp}
                data-tip="Starts a session that checks this tracker against live and brings it up to date"
              >
                Follow up
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={onArchive} data-tip="Moves the whole project folder to state/plans/archive/">
              Archive
            </Button>
            <Button size="sm" variant="ghost" onClick={onDelete} data-tip="Moves the whole project to Recently deleted. It stays there 30 days.">
              Delete
            </Button>
          </span>
        </div>
      </div>
    </Card>
  )
}

function PlanRow({
  d,
  onOpen,
  action,
  onAction,
  onDelete,
  busy,
}: {
  d: PlanItem
  onOpen: () => void
  action: string
  onAction: () => void
  onDelete?: () => void
  busy: boolean
}) {
  return (
    <li className="pl-row">
      {/* A document backed entry (library/*.link.json) opens the document where it lives; nothing of it is read here, so it has no Archive. */}
      {d.link ? (
        <a className="pl-row-main" href={safeHref(d.link) ?? undefined} target="_blank" rel="noreferrer noopener">
          <span className="pl-row-top">
            <span className="pl-row-title">{d.title}</span>
            <StatusPill status={d.status} />
            <Pill tone="info">Document</Pill>
          </span>
          {d.summary && <span className="pl-row-sum">{d.summary}</span>}
        </a>
      ) : (
        <button type="button" className="pl-row-main" onClick={onOpen}>
          <span className="pl-row-top">
            <span className="pl-row-title">{d.title}</span>
            <StatusPill status={d.status} />
            {d.type !== 'plan' && <Pill tone="neutral">{typeLabel(d)}</Pill>}
            {d.type === 'plan' && !d.sbar && <Pill tone="warning">Not SBAR</Pill>}
            <DupePills twin={d.twin} similar={d.similar} />
          </span>
          {d.summary && <span className="pl-row-sum">{d.summary}</span>}
        </button>
      )}
      <span className="pl-row-side">
        <Tickets d={d} />
        <span className="pl-faint">{fmtDay(d.updated)}</span>
        {!d.link && (
          <Button size="sm" variant="ghost" loading={busy} onClick={onAction}>
            {action}
          </Button>
        )}
        {!d.link && onDelete && (
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={onDelete}
            data-tip="Moves it to Recently deleted. It stays there 30 days."
          >
            Delete
          </Button>
        )}
      </span>
    </li>
  )
}

// builds with real PR activity that no tracker names. A build that runs on a borrowed key or
// from a session brief never reached this page (the platform access redesign, 10/19 to 10/20).
// Done trackers whose only open ticket is an intake. Nothing for us to do, they archive on their own
// once person's work ticket off the intake closes, so they sit in a compact strip below the live work.
// Builds that are merged and live where only documentation and the ticket close are left. They leave the
// active grid so it shows work in motion, and leave this strip when those steps are ticked.
function WrapUpStrip({ rows, onOpen }: { rows: PlanProject[]; onOpen: (id: string) => void }) {
  if (!rows.length) return null
  return (
    <Card className="pl-awaiting">
      <h3 className="pl-sec">Built, waiting on docs and ticket close</h3>
      <p className="pl-faint">
        The code is merged and live. Each leaves this list when its documentation and close-out steps are done.
      </p>
      <ul className="pl-rows">
        {rows.map((p) => {
          const t = p.tracker
          const open = Object.entries(t?.ticket_status || {}).filter(([, v]) => !v.done)
          return (
            <li key={p.id} className="pl-row">
              <div className="pl-row-main">
                <div className="pl-row-top">
                  <Pill tone="info" dot>
                    Wrapping up
                  </Pill>
                  {open.map(([k, v]) => (
                    <a key={k} href={v.url} target="_blank" rel="noreferrer" data-tip={`${k}: ${v.status}`}>
                      {k}
                    </a>
                  ))}
                </div>
                <div className="pl-row-title">{p.title}</div>
                <ul className="pl-faint">
                  {(t?.wrap_steps || []).map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </div>
              <div className="pl-untracked-acts">
                {t && (
                  <Button size="sm" variant="ghost" onClick={() => onOpen(t.id)}>
                    Open tracker
                  </Button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

function AwaitingStrip({
  rows,
  onOpen,
  onArchive,
  onDelete,
}: {
  rows: PlanProject[]
  onOpen: (id: string) => void
  onArchive: (p: PlanProject) => void
  onDelete: (p: PlanProject) => void
}) {
  if (!rows.length) return null
  return (
    <Card className="pl-awaiting">
      <h3 className="pl-sec">Done, waiting on a work ticket</h3>
      <p className="pl-faint">
        Built and complete. The work ran against the intake, and each card archives itself once person creates the work ticket off it and the
        nightly close-out closes that ticket.
      </p>
      <ul className="pl-rows">
        {rows.map((p) => {
          const t = p.tracker
          const intakes = Object.entries(t?.ticket_status || {}).filter(([, v]) => v.intake && !v.done)
          return (
            <li key={p.id} className="pl-row">
              <div className="pl-row-main">
                <div className="pl-row-top">
                  <Pill tone="success" dot>
                    Done
                  </Pill>
                  {intakes.map(([k, v]) => (
                    <a key={k} href={v.url} target="_blank" rel="noreferrer" data-tip={`Intake ${k}: ${v.status}`}>
                      {k}
                    </a>
                  ))}
                  <span className="pl-faint">No work ticket yet</span>
                </div>
                <div className="pl-row-title">{p.title}</div>
                {t?.summary && <div className="pl-row-sum">{t.summary}</div>}
              </div>
              <div className="pl-untracked-acts">
                {t && (
                  <Button size="sm" variant="ghost" onClick={() => onOpen(t.id)}>
                    Open tracker
                  </Button>
                )}
                <Button size="sm" variant="ghost" onClick={() => onArchive(p)} data-tip="Archive now instead of waiting">
                  Archive
                </Button>
                <Button size="sm" variant="ghost" onClick={() => onDelete(p)} data-tip="Moves it to Recently deleted for 30 days">
                  Delete
                </Button>
              </div>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

function UntrackedStrip({
  u,
  busy,
  onCreate,
  onDismiss,
}: {
  u: PlanUntracked
  busy: string
  onCreate: (r: PlanUntrackedRow) => void
  onDismiss: (r: PlanUntrackedRow) => void
}) {
  if (u.state === 'error') return <p className="pl-note">Untracked work check failed ({u.errors[0] || 'unknown error'}).</p>
  if (!u.rows.length) return null
  return (
    <Card className="pl-untracked">
      <h3 className="pl-sec">Untracked work</h3>
      <p className="pl-faint">
        Ticket keys with {u.min_prs} or more PRs in the last {u.window_days} days that no tracker names.
      </p>
      <ul className="pl-rows">
        {u.rows.map((r) => (
          <li key={r.key} className="pl-row">
            <div className="pl-row-main">
              <div className="pl-row-top">
                <a href={r.url} target="_blank" rel="noreferrer">
                  {r.key}
                </a>
                {r.ticket_status && <Pill tone={r.ticket_done ? 'neutral' : 'info'}>{r.ticket_status}</Pill>}
                <span className="pl-faint">{r.prs.length} PRs</span>
              </div>
              <div className="pl-row-title">{r.ticket_title || r.prs[0]?.title}</div>
              <div className="pl-row-sum">
                {r.prs.slice(0, 6).map((p, i) => (
                  <span key={p.ref}>
                    {i > 0 && ', '}
                    <a href={p.url} target="_blank" rel="noreferrer" data-tip={p.title}>
                      {p.ref.replace(/^\S+ /, '')}
                    </a>
                  </span>
                ))}
                {r.prs.length > 6 && ` and ${r.prs.length - 6} more`}
              </div>
            </div>
            <div className="pl-untracked-acts">
              <Button
                size="sm"
                disabled={busy === r.key}
                onClick={() => onCreate(r)}
                data-tip={`Writes state/plans/projects/${r.slug}/tracker.md`}
              >
                Create tracker
              </Button>
              <Button
                size="sm"
                variant="ghost"
                disabled={busy === r.key}
                onClick={() => onDismiss(r)}
                data-tip="Not a project. Stops listing this key."
              >
                Not a project
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}

// A name already taken at the destination. Both copies side by side, then Replace (the old one goes to
// Recently deleted, nothing is lost) or Keep both (the incoming one gets a -2 name). Never "rename one".
const CLASH_TEXT: Record<PlanCollision['verb'], { title: string; existing: string; incoming: string; replace: string }> = {
  archive: {
    title: 'Already in the archive',
    existing: 'In the archive now',
    incoming: 'Archiving this',
    replace: 'Replace archived copy',
  },
  restore: { title: 'A live copy exists', existing: 'Live now', incoming: 'Restoring this', replace: 'Replace live copy' },
  undelete: { title: 'That name is taken again', existing: 'There now', incoming: 'Bringing back', replace: 'Replace current copy' },
}

function Copy({ label, c }: { label: string; c: PlanCollision['existing'] }) {
  return (
    <div className="pl-clash-col">
      <span className="pl-clash-label">{label}</span>
      <b className="pl-clash-title">{c.title}</b>
      <span className="pl-faint">{c.id}</span>
      <span className="pl-faint">
        Written {stamp(c.updated_utc)}, {c.files} {c.files === 1 ? 'file' : 'files'}, {Math.max(1, Math.round(c.size / 1024))} KB
      </span>
    </div>
  )
}

function ClashDialog({
  clash,
  trashDays,
  onClose,
  onChoose,
}: {
  clash: PlanCollision | null
  trashDays: number
  onClose: () => void
  onChoose: (choice: PlanChoice) => Promise<void>
}) {
  const [busy, setBusy] = useState<PlanChoice | ''>('')
  const [err, setErr] = useState('')
  const last = useRef<PlanCollision | null>(null)
  if (clash) last.current = clash
  const c = clash ?? last.current
  if (!c) return null
  const t = CLASH_TEXT[c.verb]
  const go = async (choice: PlanChoice) => {
    setBusy(choice)
    setErr('')
    try {
      await onChoose(choice)
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy('')
    }
  }
  return (
    <Modal
      open={!!clash}
      onClose={() => {
        if (!busy) onClose()
      }}
      role="alertdialog"
      size="md"
      hue="amber"
      title={t.title}
      subtitle={c.destination}
      busy={!!busy}
      footer={
        <div className="modal-foot">
          <div className="modal-foot-start" />
          <Button variant="secondary" disabled={!!busy} onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="secondary"
            loading={busy === 'keep_both'}
            disabled={!!busy && busy !== 'keep_both'}
            onClick={() => void go('keep_both')}
          >
            Keep both
          </Button>
          <Button variant="danger" loading={busy === 'replace'} disabled={!!busy && busy !== 'replace'} onClick={() => void go('replace')}>
            {t.replace}
          </Button>
        </div>
      }
    >
      <div className="pl-clash">
        <Copy label={t.existing} c={c.existing} />
        <Copy label={t.incoming} c={c.incoming} />
      </div>
      <p className="pl-faint">
        Keep both saves the incoming copy as {c.keep_both_to}. Replace moves the other copy to Recently deleted, where it stays {trashDays}{' '}
        days and can be brought back.
      </p>
      {err && (
        <p className="pl-err" role="alert">
          {err}
        </p>
      )}
    </Modal>
  )
}

function TrashSection({
  rows,
  days,
  busy,
  onUndo,
}: {
  rows: PlanTrashRow[]
  days: number
  busy: string
  onUndo: (r: PlanTrashRow) => void
}) {
  if (!rows.length) return null
  return (
    <Card className="pl-trash">
      <h3 className="pl-sec">Recently deleted ({rows.length})</h3>
      <p className="pl-faint">Deleted plans wait here for {days} days, then they are gone for good. Undo puts one back where it was.</p>
      <ul className="pl-rows">
        {rows.map((r) => (
          <li key={r.name} className="pl-row">
            <div className="pl-row-main">
              <span className="pl-row-top">
                <span className="pl-row-title">{r.title}</span>
                <Pill tone="neutral">{r.kind === 'project' ? 'Project' : 'Plan'}</Pill>
              </span>
              <span className="pl-row-sum">{r.path}</span>
            </div>
            <span className="pl-row-side">
              <span className="pl-faint">
                Deleted {stamp(r.deleted_utc)}, {r.days_left} {r.days_left === 1 ? 'day' : 'days'} left
              </span>
              <Button size="sm" variant="ghost" loading={busy === r.name} onClick={() => onUndo(r)}>
                Undo
              </Button>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export default function Plans() {
  const { data, error, reload } = usePlans()
  const { toast } = useToast()
  const { confirm: ask, dialog } = useConfirm()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState('')
  const [clash, setClash] = useState<{ c: PlanCollision; run: (choice: PlanChoice) => Promise<void> } | null>(null)
  const view = (VIEWS as string[]).includes(params.get('view') || '') ? (params.get('view') as View) : 'projects'
  const openId = params.get('d')

  const setParam = (k: string, v: string | null) =>
    setParams(
      (p) => {
        const n = new URLSearchParams(p)
        if (v) n.set(k, v)
        else n.delete(k)
        return n
      },
      { replace: true },
    )
  const open = (id: string | null) => setParam('d', id)

  const all: PlanItem[] = data
    ? [
        ...[...data.projects, ...data.archived.projects].flatMap((p) => (p.tracker ? [p.tracker, ...p.docs] : p.docs)),
        ...data.library,
        ...data.archived.library,
      ]
    : []
  const shown = openId ? all.find((d) => d.id === openId) : undefined

  const needle = q.trim().toLowerCase()
  const hit = (d: PlanItem) =>
    !needle || `${d.title} ${d.summary} ${d.next} ${d.tickets.join(' ')} ${d.name}`.toLowerCase().includes(needle)
  const projHit = (p: PlanProject) =>
    !needle || p.title.toLowerCase().includes(needle) || (p.tracker ? hit(p.tracker) : false) || p.docs.some(hit)
  const allProjects = (data?.projects || []).filter(projHit)
  const projects = allProjects.filter((p) => !p.awaiting_ticket && !p.review?.wrap_up)
  const wrapping = allProjects.filter((p) => !p.awaiting_ticket && p.review?.wrap_up)
  const awaiting = allProjects.filter((p) => p.awaiting_ticket)
  const library = (data?.library || []).filter(hit)
  const archProjects = (data?.archived.projects || []).filter(projHit)
  const archLibrary = (data?.archived.library || []).filter(hit)

  const trash = data?.trash || []
  const trashDays = data?.trash_days ?? 30
  // A taken name opens the Replace or Keep both dialog instead of failing. The dialog re-runs the same move
  // with the choice, and closes only when that succeeds.
  const move = async (target: { id: string; version: string; name: string }, restore: boolean, choice?: PlanChoice) => {
    let r: Awaited<ReturnType<typeof postPlanArchive>>
    try {
      r = restore ? await postPlanRestore(target.id, target.version, choice) : await postPlanArchive(target.id, target.version, choice)
    } catch (e) {
      if (e instanceof PlanCollisionError) {
        setClash({ c: e.collision, run: (ch) => move(target, restore, ch) })
        return
      }
      throw e
    }
    setClash(null)
    open(null)
    toast('success', `${restore ? 'Restored' : 'Archived'} ${target.name}`, {
      description: r.replaces
        ? `Replaced the copy at ${r.replaces}. It is in Recently deleted for ${trashDays} days.`
        : choice === 'keep_both'
          ? `Kept both. This one is at state/plans/${r.to}`
          : restore
            ? `Back in state/plans/${r.to}`
            : 'Moved to state/plans/archive/. Restore brings it back.',
    })
    reload()
  }
  const { data: sessions, reload: reloadSessions } = useTackleSessions()
  // The picker shows only when the runtime declared the optional `sessions` verb. Otherwise the button starts a new session at once.
  const { data: caps } = useRuntimeCaps()
  const [picking, setPicking] = useState<PlanProject | null>(null)
  const followUp = async (p: PlanProject) => {
    if (pickerOn(caps)) {
      setPicking(p)
      return
    }
    setBusy(`follow-${p.slug}`)
    try {
      await postPlanFollowUp(p.slug)
      toast('success', `Follow up started for ${p.title}`)
      reloadSessions()
    } catch (e) {
      toast('error', `Could not start a Follow up for ${p.title}`, { description: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy('')
    }
  }
  const slugOf = (id: string) => (id.split('/').pop() || id).replace(/\.md$/, '')
  const remove = async (target: { id: string; version: string; name: string }) => {
    const slug = slugOf(target.id)
    await ask({
      title: `Delete ${target.name}?`,
      body: `Moves ${target.id} to Recently deleted. It stays there ${trashDays} days and Undo brings it back, then it is removed for good. A project goes with its tracker and every document.`,
      confirmLabel: 'Delete',
      danger: true,
      requireText: slug,
      requireTextLabel: `Type ${slug} to confirm`,
      action: async () => {
        await postPlanDelete(target.id, target.version)
        open(null)
        toast('success', `Deleted ${target.name}`, { description: `In Recently deleted for ${trashDays} days.` })
        reload()
      },
    })
  }
  const undo = async (r: PlanTrashRow, choice?: PlanChoice) => {
    setBusy(r.name)
    try {
      const res = await postPlanUndelete(r.name, choice)
      setClash(null)
      toast('success', `Brought back ${r.title}`, { description: `Now at state/plans/${res.to}` })
      reload()
    } catch (e) {
      if (e instanceof PlanCollisionError) setClash({ c: e.collision, run: (ch) => undo(r, ch) })
      else toast('error', `Could not bring back ${r.title}`, { description: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy('')
    }
  }
  const quick = async (target: { id: string; version: string; name: string }, restore: boolean, confirmFirst = false) => {
    if (confirmFirst) {
      const ok = await ask({
        title: `Archive ${target.name}?`,
        body: 'Moves the whole project folder, tracker and documents, to state/plans/archive/. Nothing is deleted and Restore brings it back.',
        confirmLabel: 'Archive',
      })
      if (!ok) return
    }
    setBusy(target.id)
    try {
      await move(target, restore)
    } catch (e) {
      toast('error', `Could not move ${target.name}`, { description: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy('')
    }
  }

  const createTracker = async (r: PlanUntrackedRow) => {
    const ok = await ask({
      title: `Create a tracker for ${r.key}?`,
      body: `Writes state/plans/projects/${r.slug}/tracker.md with the ${r.prs.length} PRs found. It starts as a skeleton, so reconcile it against live before relying on it.`,
      confirmLabel: 'Create tracker',
    })
    if (!ok) return
    setBusy(r.key)
    try {
      const res = await postPlanCreate(r.key, r.slug, r.ticket_title || r.key)
      toast('success', `Tracker created for ${r.key}`, { description: `state/plans/${res.path}` })
      reload()
      open(res.path)
    } catch (e) {
      toast('error', `Could not create a tracker for ${r.key}`, { description: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy('')
    }
  }
  const dismissUntracked = async (r: PlanUntrackedRow) => {
    setBusy(r.key)
    try {
      await postPlanDismiss(r.key)
      toast('success', `${r.key} will not be listed again`, { description: 'Kept in state/plans/.untracked-ignore.json' })
      reload()
    } catch (e) {
      toast('error', `Could not dismiss ${r.key}`, { description: e instanceof Error ? e.message : String(e) })
    } finally {
      setBusy('')
    }
  }

  const counts = data?.counts
  const tabs: SegmentedOption<View>[] = [
    { value: 'projects', label: `Projects${counts ? ` (${counts.projects})` : ''}` },
    { value: 'library', label: `Plan library${counts ? ` (${counts.library})` : ''}` },
    { value: 'archive', label: `Archive${counts ? ` (${counts.archived})` : ''}` },
  ]
  const lede = {
    projects:
      'One tracker per thing we are actively building. The card shows where it stands, the next step and progress on the tracker checklist. The project documents open from the card.',
    library: 'Standalone plans in SBAR form (Situation, Background, Assessment, Recommendation) that are not a build yet.',
    archive:
      'Finished or dropped projects and plans. Restore moves one back. Delete moves one to Recently deleted, where Undo brings it back for 30 days.',
  }[view]
  const jiraNote =
    data && (data.jira.state === 'error' || data.jira.state === 'stale')
      ? `Ticket status check failed (${data.jira.errors[0] || 'unknown error'}).`
      : ''

  return (
    <div className="hub">
      <HubHeader
        title="Plans"
        subtitle="What we are building and the plans behind it. Messages are not tracked here, they go straight to Teams, Outlook or the chat."
      />
      <div className="hub-body">
        <div className="page">
          <Toolbar label="Plans" onRefresh={reload} updatedAt={data ? new Date(data.generated_utc) : null}>
            <Segmented label="View" options={tabs} value={view} onChange={(v) => setParam('view', v === 'projects' ? null : v)} />
            <Input
              type="search"
              aria-label="Search plans"
              placeholder="Search title, summary, ticket"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </Toolbar>
          <p className="pl-lede" style={{ marginTop: 'var(--space-3)' }}>
            {lede}
          </p>
          {jiraNote && <p className="pl-note">{jiraNote}</p>}
          {error && !data ? (
            <LoadError title="Could not load state/plans" error={error} />
          ) : !data ? (
            <Skeleton variant="lines" count={10} label="Loading plans" />
          ) : view === 'projects' ? (
            <>
              {data.untracked && !needle && (
                <UntrackedStrip u={data.untracked} busy={busy} onCreate={createTracker} onDismiss={dismissUntracked} />
              )}
              {projects.length ? (
                <div className="pl-grid">
                  {projects.map((p) => (
                    <ProjectCard
                      key={p.id}
                      p={p}
                      onOpen={open}
                      onArchive={() => quick({ id: p.id, version: p.version, name: p.title }, false, true)}
                      onDelete={() => void remove({ id: p.id, version: p.version, name: p.title })}
                      onFollowUp={() => void followUp(p)}
                      followBusy={busy === `follow-${p.slug}`}
                      session={sessions?.[`plan-${p.slug}`]}
                    />
                  ))}
                </div>
              ) : (
                <EmptyState
                  compact
                  icon={needle ? <IconSearch /> : undefined}
                  title={needle ? 'No matching project' : 'No active projects'}
                />
              )}
              <WrapUpStrip rows={wrapping} onOpen={open} />
              <AwaitingStrip
                rows={awaiting}
                onOpen={open}
                onArchive={(p) => quick({ id: p.id, version: p.version, name: p.title }, false, true)}
                onDelete={(p) => void remove({ id: p.id, version: p.version, name: p.title })}
              />
            </>
          ) : view === 'library' ? (
            <Card>
              {library.length ? (
                <ul className="pl-rows">
                  {library.map((d) => (
                    <PlanRow
                      key={d.id}
                      d={d}
                      onOpen={() => open(d.id)}
                      action="Archive"
                      busy={busy === d.id}
                      onAction={() => quick({ id: d.id, version: d.version, name: d.title }, false)}
                      onDelete={() => void remove({ id: d.id, version: d.version, name: d.title })}
                    />
                  ))}
                </ul>
              ) : (
                <EmptyState
                  compact
                  icon={needle ? <IconSearch /> : undefined}
                  title={needle ? 'No matching plan' : 'The plan library is empty'}
                />
              )}
            </Card>
          ) : (
            <>
              {archProjects.length > 0 || archLibrary.length > 0 || needle || !trash.length ? (
            <Card>
              {!archProjects.length && !archLibrary.length ? (
                <EmptyState compact title={needle ? 'Nothing matching in the archive' : 'The archive is empty'} />
              ) : (
                <>
                  {archProjects.length > 0 && <h3 className="pl-sec">Projects</h3>}
                  <ul className="pl-rows">
                    {archProjects.map((p) => {
                      const head: PlanItem | undefined = p.tracker || p.docs[0]
                      return head ? (
                        <PlanRow
                          key={p.id}
                          d={{ ...head, title: p.title, status: p.status, twin: p.twin, similar: [] }}
                          onOpen={() => open(head.id)}
                          action="Restore"
                          busy={busy === p.id}
                          onAction={() => quick({ id: p.id, version: p.version, name: p.title }, true)}
                          onDelete={() => void remove({ id: p.id, version: p.version, name: p.title })}
                        />
                      ) : null
                    })}
                  </ul>
                  {archLibrary.length > 0 && <h3 className="pl-sec">Plans</h3>}
                  <ul className="pl-rows">
                    {archLibrary.map((d) => (
                      <PlanRow
                        key={d.id}
                        d={d}
                        onOpen={() => open(d.id)}
                        action="Restore"
                        busy={busy === d.id}
                        onAction={() => quick({ id: d.id, version: d.version, name: d.title }, true)}
                        onDelete={() => void remove({ id: d.id, version: d.version, name: d.title })}
                      />
                    ))}
                  </ul>
                </>
              )}
            </Card>
              ) : null}
              {!needle && <TrashSection rows={trash} days={trashDays} busy={busy} onUndo={(r) => void undo(r)} />}
            </>
          )}
        </div>
      </div>

      <Modal
        open={!!shown}
        onClose={() => open(null)}
        variant="sheet"
        size="lg"
        hue="teal"
        title={shown?.title || ''}
        subtitle={shown?.id}
        cancelLabel="Close"
      >
        {shown && <Reader key={shown.id} d={shown} onOpenRel={(id) => open(id)} onMove={move} onDelete={remove} />}
      </Modal>
      <ClashDialog
        clash={clash?.c ?? null}
        trashDays={trashDays}
        onClose={() => setClash(null)}
        onChoose={(ch) => clash?.run(ch) ?? Promise.resolve()}
      />
      {picking && <FollowUpModal key={picking.slug} p={picking} onClose={() => setPicking(null)} />}
      {dialog}
    </div>
  )
}
