// The session database slot. The server adds its routes only when a consumer sets the provider, so a 404 from GET api/session-store
// means the slot is off: the page is hidden and its route absent. This file holds the wording and the decisions, free of React and the
// data layer, so tests/sessionStoreSlot.test.mjs can load it as it is.

export interface SessionStoreRun {
  at: string
  ok: boolean
  seconds: number
  before_bytes?: number | null
  after_bytes?: number | null
  returned_bytes?: number | null
  why?: string | null
}

export interface SessionStoreState {
  error?: string
  label?: string
  db_bytes?: number | null
  wal_bytes?: number | null
  free_bytes?: number | null
  need_bytes?: number | null
  layout_note?: string
  expected?: { bytes?: number | null; note?: string }
  estimate?: { seconds?: number | null; basis?: string | null; note?: string | null }
  warnings?: { kind: string; text: string }[]
  /** Absent means the provider did not say, which is not the same as nothing running. */
  busy?: { kind: string; label: string }[]
  running?: { since: string; label?: string } | null
  history?: { date: string; db_bytes: number | null }[]
  last?: SessionStoreRun | null
  can_compact: boolean
  disabled_reason?: string | null
  /** Set on the answer to a start, before the first status that shows the run. */
  started?: boolean
  slot?: 'off'
}

/** The state the app uses while the slot is off: empty, and marked so nothing treats it as a failure. */
export const SESSION_STORE_OFF: SessionStoreState = { can_compact: false, slot: 'off' }

export function sessionStoreSlot(d: SessionStoreState | null | undefined): 'on' | 'off' | 'unknown' {
  if (!d) return 'unknown'
  return d.slot === 'off' ? 'off' : 'on'
}

const GIB = 1024 ** 3
const MIB = 1024 ** 2

export function fmtBytes(b: number | null | undefined): string {
  if (b === null || b === undefined) return 'unknown'
  return Math.abs(b) >= 0.1 * GIB ? `${(b / GIB).toFixed(1)} GiB` : `${Math.round(b / MIB)} MiB`
}

export function fmtDuration(s: number | null | undefined): string {
  if (s === null || s === undefined) return 'not measured yet'
  if (s < 90) return `${Math.round(s)} seconds`
  if (s < 5400) return `about ${Math.round(s / 60)} minutes`
  return `about ${(s / 3600).toFixed(1)} hours`
}

/** How long a run takes: the estimate, else the last run that finished. */
export function runSeconds(d: SessionStoreState): number | null {
  return d.estimate?.seconds ?? (d.last?.ok ? d.last.seconds : null)
}

export function growthLine(d: SessionStoreState): string {
  const hist = (d.history ?? []).filter((h) => h.db_bytes)
  if (hist.length < 2 || !d.db_bytes) return 'Not enough history yet'
  const diff = d.db_bytes - (hist[0].db_bytes ?? 0)
  return `${diff >= 0 ? 'Up' : 'Down'} ${fmtBytes(Math.abs(diff))} since ${hist[0].date}`
}

/** What a compaction stops, as lines for the confirm. A status that does not say is a warning, never "nothing". */
export function stopLines(d: SessionStoreState): string[] {
  if (!d.busy) return ['The running work could not be read, so this may stop work that is not listed here.']
  if (!d.busy.length) return ['Nothing is running right now.']
  const n = d.busy.length
  const lines = d.busy.slice(0, 6).map((b) => `${b.kind}: ${b.label}`)
  return [`This stops ${n} running item${n === 1 ? '' : 's'}:`, ...lines, ...(n > 6 ? [`and ${n - 6} more`] : [])]
}

export function lastLine(l: SessionStoreRun): string {
  if (!l.ok) return `did not finish. ${l.why || 'No reason recorded.'}`
  return `took ${fmtDuration(l.seconds)}, ${fmtBytes(l.before_bytes)} to ${fmtBytes(l.after_bytes)}, ${fmtBytes(l.returned_bytes)} back.`
}

export function storeTone(d: SessionStoreState): { tone: 'info' | 'warning' | 'danger' | 'success'; word: string } {
  if (d.error) return { tone: 'warning', word: 'unreadable' }
  if (d.running || d.started) return { tone: 'info', word: 'compacting' }
  if (d.last && !d.last.ok) return { tone: 'danger', word: 'last run failed' }
  if (d.warnings?.length) return { tone: 'warning', word: 'needs attention' }
  return { tone: 'success', word: 'ok' }
}
