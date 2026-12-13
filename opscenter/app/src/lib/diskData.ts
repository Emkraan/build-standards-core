// Data for the disk cleanup page: one live store for the last scan, and the writes. A clean is a dry run first, then a real call that
// repeats the typed confirm the server compares (DESIGN.md 12.134).
import { createLiveStore } from './data'
import type { CleanRow, DiskState } from './diskSlot'
import { DISK_OFF } from './diskSlot'

const BASE = import.meta.env?.BASE_URL || './'

/** A 404 is the slot being off, never an error. */
export async function fetchDisk(): Promise<DiskState> {
  const res = await fetch(`${BASE}api/disk`, { cache: 'no-cache' })
  if (res.status === 404) return DISK_OFF
  const j = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((j as { error?: string }).error || `api/disk -> ${res.status}`)
  return j as DiskState
}
export const useDisk = createLiveStore(fetchDisk, 60_000)

async function diskPost<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = await res.json().catch(() => ({}))
  if (!res.ok) {
    const e = j as { error?: string; rows?: { name: string }[]; cap?: number }
    const rows = Array.isArray(e.rows) && e.rows.length ? ` (${e.rows.length} eligible, cap ${e.cap ?? '?'}: ${e.rows.slice(0, 5).map((r) => r.name).join(', ')})` : ''
    throw new Error(`${e.error || `${path} -> ${res.status}`}${rows}`)
  }
  return j as T
}

export interface CleanAnswer {
  results: CleanRow[]
  freed_mb: number
  dry_run: boolean
  after: { id: string; eligible: number }[]
}
export const postDiskScan = () => diskPost<DiskState>('api/disk/scan', {})
export const postDiskPlan = (categories: string[]) => diskPost<CleanAnswer>('api/disk/clean', { categories, dry_run: true })
export const postDiskClean = (categories: string[], confirm: string) =>
  diskPost<CleanAnswer>('api/disk/clean', { categories, dry_run: false, confirm })
