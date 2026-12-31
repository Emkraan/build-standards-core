// The worktree cleanup slot (opscenter/DESIGN.md 12.116 and 12.117). The server adds the worktree routes only when a consumer
// configures the module, so a 404 from GET api/worktrees means the slot is off: the page is hidden and its route absent. This
// file holds the decisions, free of React and the data layer, so tests/worktreesSlot.test.mjs can load it as it is.

export type WorktreeSlot = 'on' | 'off' | 'unknown'

export interface WorktreeRow {
  path: string
  name: string
  branch: string
  tip?: string
  state: 'remove' | 'review' | 'idle' | 'keep'
  reasons: string[]
  pr: { number: number; state: string } | null
  dirty_files: number
  ahead: number
  size_mb: number
  last_commit?: string | null
}

export interface WorktreeState {
  checked_utc: string | null
  repo_key?: string
  /** Every repo the server covers. An older server leaves it out. */
  repos?: string[]
  total: number
  total_mb: number
  remove: WorktreeRow[]
  review: WorktreeRow[]
  idle: WorktreeRow[]
  keep: WorktreeRow[]
  remove_mb: number
  review_mb: number
  idle_mb: number
  keep_mb: number
  slot?: 'off'
}

/** The state the app uses while the slot is off: empty, and marked so nothing treats it as a failure. */
export const WORKTREES_OFF: WorktreeState = {
  checked_utc: null,
  total: 0,
  total_mb: 0,
  remove: [],
  review: [],
  idle: [],
  keep: [],
  remove_mb: 0,
  review_mb: 0,
  idle_mb: 0,
  keep_mb: 0,
  slot: 'off',
}

export function worktreeSlot(data: Pick<WorktreeState, 'slot'> | null | undefined): WorktreeSlot {
  if (!data) return 'unknown'
  return data.slot === 'off' ? 'off' : 'on'
}

/** The repos to choose from: none unless there is more than one. */
export const repoChoices = (data: Pick<WorktreeState, 'repos'> | null | undefined): string[] => {
  const all = data?.repos ?? []
  return all.length > 1 ? all : []
}

/** A scan or a removal answers for one repo without the list, so the list already on screen is kept. */
export const keepRepos = (fresh: WorktreeState, shown: Pick<WorktreeState, 'repos'>): WorktreeState => ({ ...fresh, repos: fresh.repos ?? shown.repos })

export type WorktreeStateKey = 'remove' | 'review' | 'idle'
export const REMOVABLE_STATES: readonly WorktreeStateKey[] = ['remove', 'review', 'idle']

/** The plain label of a row state. A tone is never the only signal. */
export const STATE_LABEL: Record<WorktreeStateKey | 'keep', string> = {
  remove: 'Merged, safe to remove',
  review: 'Has work, review first',
  idle: 'Idle, review first',
  keep: 'Keep',
}

/** A review or idle row holds work that exists nowhere else, so it needs a backup and the counts. A merged row does not. */
export const needsBackup = (state: string): boolean => state === 'review' || state === 'idle'

/** The server accepts one row with work in it per request. */
export function splitBatch(rows: readonly WorktreeRow[]): { ok: boolean; why: string } {
  const withWork = rows.filter((r) => needsBackup(r.state)).length
  if (withWork > 1) return { ok: false, why: 'One worktree with work in it per request.' }
  return { ok: true, why: '' }
}

/** What the real request must repeat: the typed folder names, sorted and joined with commas (the server compares it exactly). */
export const confirmText = (paths: readonly string[]): string =>
  paths
    .map((p) => p.replace(/\/+$/, '').split('/').pop() || p)
    .sort()
    .join(',')

/** The counts a review or idle row would lose, which the real request repeats so a row that moved is refused. */
export function countsFor(rows: readonly { path: string; dirty_files?: number; ahead?: number }[]): Record<string, { dirty_files: number; ahead: number }> {
  const out: Record<string, { dirty_files: number; ahead: number }> = {}
  for (const r of rows) out[r.path] = { dirty_files: r.dirty_files ?? 0, ahead: r.ahead ?? 0 }
  return out
}

export interface RemoveResult {
  path: string
  ok: boolean
  message: string
}

/** The read back verdict: every row must say ok. Anything else is a failure and the message is what the server said. */
export function removeVerdict(results: readonly RemoveResult[] | null | undefined): { ok: boolean; lines: string[] } {
  const list = results ?? []
  if (list.length === 0) return { ok: false, lines: ['The server returned no result, so nothing is confirmed.'] }
  return { ok: list.every((r) => r.ok === true), lines: list.map((r) => `${confirmText([r.path])}: ${r.message}`) }
}

/** The facts to show before a typed confirm: what would be lost, in plain words. */
export function lostLine(r: Pick<WorktreeRow, 'dirty_files' | 'ahead' | 'state'>): string {
  if (r.state === 'remove') return 'Nothing is lost, the pull request is merged.'
  const f = r.dirty_files
  const a = r.ahead
  return `${f} changed file${f === 1 ? '' : 's'} and ${a} commit${a === 1 ? '' : 's'} not on a remote branch. A backup is saved first.`
}
