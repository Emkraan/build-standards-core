// Table filter logic shared by the list pages that use the filter bar.
// Pure functions only (no React, no imports), so tests/tableFilters.test.mjs can run them as they are.
// Rules: OR inside a facet, AND across facets, a facet's counts ignore that facet's own selection, a
// "Show only" chip counts what it would leave, and the state is the URL so a filtered view is shareable
// and survives a refresh.

export interface Facet<T> {
  key: string
  label: string
  /** The values this row has for the facet (a row may carry several, or none). */
  values: (row: T) => string[]
  /** Order of the values in the dropdown. Default: most rows first, then A to Z. */
  order?: string[]
}

export interface Chip<T> {
  key: string
  label: string
  test: (row: T) => boolean
}

export interface FilterState {
  q: string
  facets: Record<string, string[]>
  chips: string[]
}

export const EMPTY_FILTER: FilterState = { q: '', facets: {}, chips: [] }

const SEP = '|'

export function activeCount(s: FilterState): number {
  return (s.q.trim() ? 1 : 0) + Object.values(s.facets).reduce((n, v) => n + v.length, 0) + s.chips.length
}

function tokens(q: string): string[] {
  return q.toLowerCase().split(/\s+/).filter(Boolean)
}

/** Rows that pass the text, the facets (except `skipFacet`) and the chips (except `skipChip`). */
export function applyFilters<T>(
  rows: T[],
  s: FilterState,
  facets: Facet<T>[],
  chips: Chip<T>[],
  textOf: (row: T) => string,
  skipFacet?: string,
  skipChip?: string,
): T[] {
  const words = tokens(s.q)
  return rows.filter((row) => {
    if (words.length) {
      const hay = textOf(row).toLowerCase()
      if (!words.every((w) => hay.includes(w))) return false
    }
    for (const f of facets) {
      if (f.key === skipFacet) continue
      const want = s.facets[f.key]
      if (!want?.length) continue
      const have = f.values(row)
      if (!want.some((w) => have.includes(w))) return false
    }
    for (const c of chips) {
      if (c.key === skipChip) continue
      if (s.chips.includes(c.key) && !c.test(row)) return false
    }
    return true
  })
}

export interface FacetOption {
  value: string
  count: number
}

/** The dropdown values of one facet with the count each would show, ignoring that facet's own selection. */
export function facetOptions<T>(
  rows: T[],
  s: FilterState,
  facets: Facet<T>[],
  chips: Chip<T>[],
  textOf: (row: T) => string,
  facet: Facet<T>,
): FacetOption[] {
  const pool = applyFilters(rows, s, facets, chips, textOf, facet.key)
  const counts = new Map<string, number>()
  for (const row of pool) for (const v of new Set(facet.values(row))) counts.set(v, (counts.get(v) || 0) + 1)
  // A selected value that no row has right now stays listed with a zero so it can be unticked.
  for (const v of s.facets[facet.key] || []) if (!counts.has(v)) counts.set(v, 0)
  const order = facet.order || []
  return [...counts.entries()]
    .map(([value, count]) => ({ value, count }))
    .sort((a, b) => {
      const ia = order.indexOf(a.value)
      const ib = order.indexOf(b.value)
      if (ia !== -1 || ib !== -1) return (ia === -1 ? 999 : ia) - (ib === -1 ? 999 : ib)
      return b.count - a.count || a.value.localeCompare(b.value)
    })
}

/** How many rows a chip leaves when it is on, given everything else that is set. */
export function chipCount<T>(
  rows: T[],
  s: FilterState,
  facets: Facet<T>[],
  chips: Chip<T>[],
  textOf: (row: T) => string,
  chip: Chip<T>,
): number {
  return applyFilters(rows, s, facets, chips, textOf, undefined, chip.key).filter(chip.test).length
}

export function toggleValue(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
}

/** Reads the state from URL parameters: q, one parameter per facet key, and only. */
export function parseFilter(params: URLSearchParams, facets: { key: string }[], chips: { key: string }[]): FilterState {
  const out: FilterState = { q: params.get('q') || '', facets: {}, chips: [] }
  for (const f of facets) {
    const raw = params.get(f.key)
    if (raw) out.facets[f.key] = raw.split(SEP).filter(Boolean)
  }
  const only = params.get('only')
  if (only) out.chips = only.split(SEP).filter((k) => chips.some((c) => c.key === k))
  return out
}

/** Writes the state into a copy of the parameters, leaving every other parameter alone. */
export function writeFilter(params: URLSearchParams, s: FilterState, facets: { key: string }[]): URLSearchParams {
  const next = new URLSearchParams(params)
  const put = (k: string, v: string) => (v ? next.set(k, v) : next.delete(k))
  put('q', s.q)
  for (const f of facets) put(f.key, (s.facets[f.key] || []).join(SEP))
  put('only', s.chips.join(SEP))
  return next
}
