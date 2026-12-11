import { Button, Checkbox, IconChevronDown, IconClose, IconSearch, Input, Kbd, Popover, useShortcut } from '@kit'
import { useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { Chip, Facet, FilterState } from '../lib/tableFilters'
import {
  activeCount,
  applyFilters,
  chipCount,
  EMPTY_FILTER,
  facetOptions,
  parseFilter,
  toggleValue,
  writeFilter,
} from '../lib/tableFilters'
import './FilterBar.css'

// The one filter bar for every list page: search (focus with F), a dropdown per facet with a live count per
// value, "Show only" chips with the count each would leave, removable pills for what is on, Clear all and an
// N of M line. The state lives in the URL. `/` stays the global search palette, so this bar uses F.

export interface FilterConfig<T> {
  facets: Facet<T>[]
  chips?: Chip<T>[]
  /** The text a search matches against. */
  textOf: (row: T) => string
  /** What the rows are called in the count line, for example "entries". */
  noun: string
  placeholder?: string
}

export function useTableFilters<T>(rows: T[], cfg: FilterConfig<T>) {
  const [params, setParams] = useSearchParams()
  const chips = cfg.chips || []
  const state = useMemo(() => parseFilter(params, cfg.facets, chips), [params, cfg.facets, chips])
  const set = (next: FilterState) => setParams(writeFilter(params, next, cfg.facets), { replace: true })
  const filtered = useMemo(() => applyFilters(rows, state, cfg.facets, chips, cfg.textOf), [rows, state, cfg.facets, chips, cfg.textOf])
  return { state, set, filtered, rows, cfg }
}

export type TableFilters<T> = ReturnType<typeof useTableFilters<T>>

interface FacetMenuProps<T> {
  f: Facet<T>
  tf: TableFilters<T>
}

function FacetMenu<T>({ f, tf }: FacetMenuProps<T>) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLButtonElement | null>(null)
  const { state, set, rows, cfg } = tf
  const chips = cfg.chips || []
  const options = facetOptions(rows, state, cfg.facets, chips, cfg.textOf, f)
  const picked = state.facets[f.key] || []
  return (
    <>
      <Button
        ref={ref}
        size="sm"
        variant="secondary"
        className="fb-facet"
        aria-haspopup="dialog"
        aria-expanded={open}
        data-active={picked.length > 0 || undefined}
        onClick={() => setOpen((o) => !o)}
      >
        {f.label}
        {picked.length > 0 && <span className="fb-facet-n">{picked.length}</span>}
        <IconChevronDown />
      </Button>
      <Popover
        open={open}
        onClose={() => setOpen(false)}
        anchorRef={ref}
        label={`${f.label} filter`}
        role="dialog"
        placement="bottom-start"
      >
        <div className="fb-menu">
          {options.length === 0 ? (
            <p className="fb-none">Nothing to pick from.</p>
          ) : (
            options.map((o) => (
              <div key={o.value} className="fb-opt">
                <Checkbox
                  label={
                    <span className="fb-opt-row">
                      <span className="fb-opt-name">{o.value}</span>
                      <span className="fb-opt-n">{o.count}</span>
                    </span>
                  }
                  checked={picked.includes(o.value)}
                  onCheckedChange={() => set({ ...state, facets: { ...state.facets, [f.key]: toggleValue(picked, o.value) } })}
                />
              </div>
            ))
          )}
        </div>
      </Popover>
    </>
  )
}

export function FilterBar<T>({ tf }: { tf: TableFilters<T> }) {
  const { state, set, filtered, rows, cfg } = tf
  const chips = cfg.chips || []
  const input = useRef<HTMLInputElement | null>(null)
  useShortcut({
    id: 'oc.filter.focus',
    keys: 'f',
    description: 'Filter this list',
    group: 'General',
    handler: (e) => {
      e.preventDefault()
      input.current?.focus()
    },
  })
  const on = activeCount(state)
  const pills: { key: string; label: string; remove: () => void }[] = []
  for (const f of cfg.facets)
    for (const v of state.facets[f.key] || [])
      pills.push({
        key: `${f.key}:${v}`,
        label: `${f.label}: ${v}`,
        remove: () => set({ ...state, facets: { ...state.facets, [f.key]: toggleValue(state.facets[f.key] || [], v) } }),
      })
  for (const k of state.chips) {
    const c = chips.find((x) => x.key === k)
    if (c) pills.push({ key: `chip:${k}`, label: c.label, remove: () => set({ ...state, chips: toggleValue(state.chips, k) }) })
  }
  return (
    <div className="fb" role="search" aria-label={`Filter ${cfg.noun}`}>
      <div className="fb-row">
        <div className="fb-search">
          <IconSearch />
          <Input
            ref={input}
            type="search"
            aria-label={`Search ${cfg.noun}`}
            placeholder={cfg.placeholder || `Search ${cfg.noun}`}
            value={state.q}
            onChange={(e) => set({ ...state, q: e.target.value })}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.currentTarget.blur()
              }
            }}
          />
          <Kbd>F</Kbd>
        </div>
        {cfg.facets.map((f) => (
          <FacetMenu key={f.key} f={f} tf={tf} />
        ))}
      </div>
      {chips.length > 0 && (
        <div className="fb-row fb-only" role="group" aria-label="Show only">
          <span className="fb-label">Show only</span>
          {chips.map((c) => {
            const pressed = state.chips.includes(c.key)
            return (
              <Button
                key={c.key}
                size="sm"
                variant="ghost"
                className="fb-chip"
                aria-pressed={pressed}
                onClick={() => set({ ...state, chips: toggleValue(state.chips, c.key) })}
              >
                {c.label} <span className="fb-chip-n">{chipCount(rows, state, cfg.facets, chips, cfg.textOf, c)}</span>
              </Button>
            )
          })}
        </div>
      )}
      <div className="fb-row fb-status" aria-live="polite">
        <span className="fb-count">
          {filtered.length === rows.length ? `${rows.length} ${cfg.noun}` : `${filtered.length} of ${rows.length} ${cfg.noun}`}
        </span>
        {pills.map((p) => (
          <span key={p.key} className="fb-pill">
            {p.label}
            <button type="button" className="fb-pill-x" aria-label={`Remove ${p.label}`} onClick={p.remove}>
              <IconClose />
            </button>
          </span>
        ))}
        {on > 0 && (
          <Button size="sm" variant="ghost" onClick={() => set(EMPTY_FILTER)}>
            Clear all
          </Button>
        )}
      </div>
    </div>
  )
}
