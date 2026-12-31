// Data for the worktree cleanup page: one live store for the last scan, and the three writes. The writes are dry run first, then a
// real call that repeats the approval the dry run gave (opscenter/DESIGN.md 12.117).
import { createLiveStore } from './data'
import type { RemoveResult, WorktreeRow, WorktreeState } from './worktreesSlot'
import { WORKTREES_OFF } from './worktreesSlot'

const BASE = import.meta.env?.BASE_URL || './'

let picked: string | undefined

/** The last scan of the picked repo. A 404 is the slot being off, never an error. */
export async function fetchWorktrees(): Promise<WorktreeState> {
  const asked = picked
  const res = await fetch(`${BASE}api/worktrees${asked ? `?repo=${encodeURIComponent(asked)}` : ''}`, { cache: 'no-cache' })
  // The pick changed while this answer was on its way, so it is for the wrong repo.
  if (asked !== picked) return fetchWorktrees()
  if (res.status === 404) return WORKTREES_OFF
  const j = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((j as { error?: string }).error || `api/worktrees -> ${res.status}`)
  return j as WorktreeState
}
export const useWorktrees = createLiveStore(fetchWorktrees, 60_000)

/** Show another repo. A repo that does not load leaves the pick where it was. */
export async function pickWorktreeRepo(key: string): Promise<WorktreeState> {
  const before = picked
  picked = key
  try {
    const next = await fetchWorktrees()
    if (next.slot === 'off') throw new Error(`${key} is no longer listed`)
    return next
  } catch (e) {
    picked = before
    throw e
  }
}

async function wtPost<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((j as { error?: string }).error || `${path} -> ${res.status}`)
  return j as T
}

export interface RemovePlan {
  dry_run: true
  repo: string
  rows: (Partial<WorktreeRow> & { path: string; name: string; removable: boolean; commit_subjects?: string[]; dirty_names?: string[] })[]
  confirm_with: string
  approval: string
}
export const postWorktreeScan = (repo?: string) => wtPost<WorktreeState>('api/worktrees/scan', repo ? { repo } : {})
export const postWorktreePlan = (repo: string | undefined, paths: string[]) =>
  wtPost<RemovePlan>('api/worktrees/remove', { ...(repo ? { repo } : {}), paths, dry_run: true })
export const postWorktreeRemove = (
  repo: string | undefined,
  paths: string[],
  approval: string,
  confirm: string,
  backup: boolean,
  counts: Record<string, { dirty_files: number; ahead: number }>,
) =>
  wtPost<{ results: RemoveResult[]; state: WorktreeState }>('api/worktrees/remove', {
    ...(repo ? { repo } : {}),
    paths,
    dry_run: false,
    confirm,
    approval,
    backup,
    counts,
  })
