/**
 * routingPage - paging and the "what happened" split for the Action Center Routing tab.
 * Run: node --test tests/routingPage.test.mjs
 */

/** Rows shown at first, and added by each click on the more button. */
export const ROUTING_PAGE = 25

/** The rows to render: the first `cap`, never negative. */
export function capRows<T>(rows: readonly T[], cap: number): T[] {
  return rows.slice(0, Math.max(0, cap))
}

/** The label of the more button, or '' when nothing is left. */
export function moreLabel(total: number, cap: number, page: number = ROUTING_PAGE): string {
  const left = total - Math.max(0, cap)
  if (left <= 0) return ''
  return `Show ${Math.min(page, left)} more (${left} left)`
}

/** A fate such as "Dropped: a long reason" as a short outcome and the reason, so a long reason wraps as text. */
export function splitFate(fate: string): { kind: string; reason: string } {
  const at = fate.indexOf(': ')
  if (at < 0) return { kind: fate, reason: '' }
  return { kind: fate.slice(0, at), reason: fate.slice(at + 2) }
}
