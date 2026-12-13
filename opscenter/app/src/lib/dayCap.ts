/**
 * dayCap - how many day groups of a long log the page shows at once.
 * Run: node --test tests/dayCap.test.mjs
 */

/** Days shown at first, and added by each click on the older-days button. */
export const DAY_PAGE = 7

/** The day groups to render. A filter shows every match, so a hit on an older day is never hidden. */
export function visibleDays<T>(groups: readonly T[], cap: number, filtering: boolean): T[] {
  return filtering ? [...groups] : groups.slice(0, Math.max(0, cap))
}

/** How many day groups the cap hides. 0 while a filter is active, so the button stays away. */
export function olderDays(total: number, cap: number, filtering: boolean): number {
  return filtering ? 0 : Math.max(0, total - Math.max(0, cap))
}
