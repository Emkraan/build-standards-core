// The disk cleanup slot (DESIGN.md 12.115 and 12.134). The server adds the disk routes only when a consumer configures the
// module, so a 404 from GET api/disk means the slot is off: the page is hidden and its route absent. This file holds the decisions,
// free of React and the data layer, so tests/diskSlot.test.mjs can load it as it is.

export type DiskSlot = 'on' | 'off' | 'unknown'

export interface DiskItem {
  path: string
  name: string
  ok: boolean
  note: string
  mb?: number
}

export interface DiskCategory {
  id: string
  label: string
  policy: 'auto' | 'pressure' | 'manual'
  why: string
  cleanable: boolean
  items: DiskItem[]
  total_mb: number
  eligible_mb: number
  eligible: number
  error?: string
}

export interface DiskState {
  checked_utc: string | null
  disk: { total_gb: number; free_gb: number; used_pct: number } | null
  pressure_pct?: number
  emergency_pct?: number
  categories: DiskCategory[]
  last_clean: { at: string; freed_mb: number; removed: number; failed: number; auto: boolean } | null
  map?: unknown
  slot?: 'off'
}

/** The state the app uses while the slot is off: empty, and marked so nothing treats it as a failure. */
export const DISK_OFF: DiskState = { checked_utc: null, disk: null, categories: [], last_clean: null, slot: 'off' }

export function diskSlot(data: Pick<DiskState, 'slot'> | null | undefined): DiskSlot {
  if (!data) return 'unknown'
  return data.slot === 'off' ? 'off' : 'on'
}

/** Why a category has no Clean button, in plain words, or null when it can be cleaned. The server decides, the page only repeats it. */
export function gateReason(c: Pick<DiskCategory, 'cleanable' | 'error' | 'eligible'>): string | null {
  if (c.error) return 'The last scan of this category failed.'
  if (!c.cleanable) return 'Scan only: the consumer config does not approve this category for cleaning.'
  if (c.eligible === 0) return 'Nothing is eligible right now.'
  return null
}

export const canClean = (c: Pick<DiskCategory, 'cleanable' | 'error' | 'eligible'>): boolean => gateReason(c) === null

/** What the real request must repeat: the category ids, sorted and joined with commas (the server compares it exactly). */
export const confirmText = (ids: readonly string[]): string => [...ids].sort().join(',')

/** The plain label of a policy. */
export const POLICY_LABEL: Record<DiskCategory['policy'], string> = {
  auto: 'Cleaned by the schedule',
  pressure: 'Cleaned by the schedule under pressure',
  manual: 'Manual only',
}

export type DiskPressure = 'ok' | 'pressure' | 'emergency' | 'unknown'

/** The volume state against the thresholds the server sent. No threshold, no claim. */
export function pressureOf(s: Pick<DiskState, 'disk' | 'pressure_pct' | 'emergency_pct'>): DiskPressure {
  if (!s.disk || s.pressure_pct == null || s.emergency_pct == null) return 'unknown'
  if (s.disk.used_pct >= s.emergency_pct) return 'emergency'
  if (s.disk.used_pct >= s.pressure_pct) return 'pressure'
  return 'ok'
}

export function fmtMb(mb: number | null | undefined): string {
  const v = Math.max(0, mb ?? 0)
  return v >= 1024 ? `${(v / 1024).toFixed(1)} GB` : `${Math.round(v)} MB`
}

export interface CleanRow {
  category: string
  name: string
  path: string
  mb: number
  ok: boolean | null
  message: string
}

/** The read back verdict: every row must say ok. Anything else is a failure and the message is what the server said. */
export function cleanVerdict(results: readonly CleanRow[] | null | undefined): { ok: boolean; lines: string[] } {
  const list = results ?? []
  if (list.length === 0) return { ok: false, lines: ['The server returned no result, so nothing is confirmed.'] }
  return { ok: list.every((r) => r.ok === true), lines: list.map((r) => `${r.name}: ${r.message}`) }
}

/** After a real clean the server scans the categories again. A category that still lists eligible items was not fully cleaned. */
export function leftover(after: readonly { id: string; eligible: number }[] | null | undefined): string[] {
  return (after ?? []).filter((a) => a.eligible > 0).map((a) => a.id)
}
