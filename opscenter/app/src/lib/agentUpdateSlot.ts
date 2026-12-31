// The agent update page. The server adds its route only when a consumer sets OPSCENTER_AGENT_UPDATE, so a 404 from GET api/agent-update
// means the slot is off: the page is hidden and its route absent. This file holds the wording and the decisions, free of React and the
// data layer, so tests/agentUpdateSlot.test.mjs can load it as it is.

export interface AgentUpdateCheck {
  state: 'available' | 'current' | 'ahead' | 'held' | 'failed'
  target?: string | null
  version?: string | null
  sha?: string | null
  channel?: string | null
  detail?: string
  rc?: number | null
  at?: string
}

export interface AgentUpdatePatches {
  state: 'present' | 'missing' | 'unknown'
  rc?: number | null
  detail?: string
  at?: string
}

export interface AgentUpdateRecord {
  at: string | null
  state: 'waiting' | 'ok' | 'attention' | 'unknown'
  trigger: 'update' | 'drift' | 'release' | null
  detail: string
  head: string
}

export interface AgentUpdateRun {
  state: 'running' | 'finished' | 'lost'
  running: boolean
  started_at?: string
  anyway?: boolean
  ok?: boolean
  exit_code?: number | null
  seconds?: number
  error?: string | null
  log_tail?: string
}

export interface AgentUpdateState {
  error?: string
  generated_at?: string
  channel?: string
  installed?: { line: string | null; version: string | null; error?: string | null } | null
  check?: AgentUpdateCheck | null
  /** Why the cached check was dropped: it was made against another install. A new one starts by itself. */
  check_discarded?: string | null
  refreshing?: boolean
  /** Null when the consumer set no check command: the row is then not shown. */
  patches?: AgentUpdatePatches | null
  patches_checked?: boolean
  after_update?: AgentUpdateRecord | null
  run?: AgentUpdateRun | null
  marker?: boolean
  can_update: boolean
  update_reason?: string | null
  starting?: boolean
  slot?: 'off'
}

/** The state the app uses while the slot is off: empty, and marked so nothing treats it as a failure. */
export const AGENT_UPDATE_OFF: AgentUpdateState = { can_update: false, slot: 'off' }

export function agentUpdateSlot(d: AgentUpdateState | null | undefined): 'on' | 'off' | 'unknown' {
  if (!d) return 'unknown'
  return d.slot === 'off' ? 'off' : 'on'
}

export type When = (iso: string | null | undefined) => string
const plain: When = (iso) => iso || 'unknown time'

export function fmtSeconds(s: number | null | undefined): string {
  if (s === null || s === undefined) return ''
  return s < 90 ? `${Math.round(s)} seconds` : `about ${Math.round(s / 60)} minutes`
}

/** The Update row. A failed check says so and says it does not know. It is never worded as up to date. */
export function checkLine(d: AgentUpdateState, ago: When = plain): string {
  const c = d.check
  if (!c) return d.check_discarded || (d.refreshing ? 'Checking now' : 'Not checked yet')
  const age = `checked ${ago(c.at)}`
  switch (c.state) {
    case 'available':
      return `Update available: ${c.target || 'a newer release'}. ${age}.`
    case 'current':
      return `Up to date${c.channel ? ` on the ${c.channel} channel` : ''}. ${age}.`
    case 'ahead':
      return `This install is newer than the selected release. ${age}.`
    case 'held':
      return `Holding at this build. ${age}.`
    default:
      return `The check failed, so I do not know. ${age}. ${c.detail || ''}`.trim()
  }
}

/** The local customisation row, or null when no check command is set so the row is not shown. */
export function patchLine(d: AgentUpdateState, ago: When = plain): string | null {
  if (!d.patches_checked) return null
  const p = d.patches
  if (!p) return 'Not read yet'
  if (p.state === 'present') return `In place (checked ${ago(p.at)})`
  if (p.state === 'missing') return `Not in place. ${p.detail || 'The after-update step should put it back within a minute.'}`
  return `Cannot tell. ${p.detail || ''}`.trim()
}

export function recordLine(d: AgentUpdateState, when: When = plain): string {
  const r = d.after_update
  if (!r) return 'No record yet. It appears after the first update or repair.'
  const what = r.trigger === 'update' ? 'after an update' : r.trigger === 'drift' ? 'after a drift' : r.trigger === 'release' ? 'after a new release' : 'recorded'
  const state = r.state === 'ok' ? 'the step is in place' : r.state === 'waiting' ? 'waiting for the update to finish' : r.state === 'attention' ? 'needs a person' : 'unknown state'
  return `${r.at ? when(r.at) : 'Unknown time'} (${what}): ${state}.${r.detail ? ` ${r.detail}` : ''}`
}

export function runLine(d: AgentUpdateState, when: When = plain): string {
  const r = d.run
  if (!r) return 'Never run from here.'
  const at = when(r.started_at)
  if (r.running) return `${at}: running${r.anyway ? ', started with Update anyway' : ''}.`
  if (r.state === 'lost') return `${at}: ${r.error || 'the process ended without a result.'}`
  const took = r.seconds === undefined ? '' : `, took ${fmtSeconds(r.seconds)}`
  return r.ok ? `${at}: finished${took}.` : `${at}: failed with exit code ${r.exit_code ?? 'none'}${took}. ${r.error || ''}`.trim()
}

/** The second confirm: what would be cut off. An unreadable list is a warning, never "nothing". */
export function busyLines(busy: string[], unreadable: boolean): string[] {
  if (!busy.length) return [unreadable ? 'What is running could not be read, so this may cut off work that is not listed here.' : 'The agent is not idle.']
  const n = busy.length
  return [`The agent is running ${n} item${n === 1 ? '' : 's'}:`, ...busy.slice(0, 6), ...(n > 6 ? [`and ${n - 6} more`] : [])]
}

export function updateTone(d: AgentUpdateState): { tone: 'info' | 'warning' | 'danger' | 'success' | 'neutral'; word: string } {
  if (d.error) return { tone: 'warning', word: 'unreadable' }
  if (d.run?.running) return { tone: 'info', word: 'updating' }
  if (d.marker) return { tone: 'info', word: 'updating elsewhere' }
  const patchBad = d.patches?.state === 'missing' || d.patches?.state === 'unknown'
  const runBad = !!d.run && !d.run.running && !d.run.ok
  if (runBad || patchBad) return { tone: 'danger', word: 'needs attention' }
  const c = d.check
  if (!c) return { tone: 'neutral', word: 'not checked' }
  if (c.state === 'failed') return { tone: 'warning', word: 'check failed' }
  if (c.state === 'available') return { tone: 'warning', word: 'update available' }
  return { tone: 'success', word: c.state === 'current' ? 'up to date' : c.state }
}
