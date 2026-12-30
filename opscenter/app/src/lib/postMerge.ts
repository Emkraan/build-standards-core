// The checks that can only run after a pull request merged (GET api/post-merge, server/modules/post_merge_checks.py): the shape of the answer and
// the small decisions the card draws from. No provider means no route, so the card is hidden. A store the server could not read has no count.
import type { CardState } from '../pages/reviews/parts'

export interface PostMergeItem {
  key: string
  repo: string
  pr: number
  title: string
  check: string
  url: string
  owner: string
  due: string
  closer: string
  status: 'pending' | 'passed' | 'failed'
  note: string
  added_utc: string
  closed_utc: string | null
  age_hours: number | null
  problem: string
  stale: boolean
}
export interface PostMergeView {
  items: PostMergeItem[]
  open: number | null
  failed: number | null
  error: string | null
}
export type PostMergeState = { configured: false } | ({ configured: true } & PostMergeView)

/** How many checks are still open, for the tab. Undefined when there is no provider, no answer yet or an unreadable store. */
export const postMergeOpen = (s: PostMergeState | null | undefined): number | undefined => (s?.configured ? (s.open ?? undefined) : undefined)

/** Red when nothing moves it on its own, green once it passed, grey while it waits for its event. */
export function postMergeCardState(i: Pick<PostMergeItem, 'status' | 'stale'>): CardState {
  if (i.status === 'passed') return 'ready'
  return i.status === 'failed' || i.stale ? 'stuck' : 'waiting'
}

/** The hours since a check was added, in plain words. */
export function spanText(hours: number | null | undefined): string {
  if (hours === null || hours === undefined) return 'unknown'
  if (hours < 1) return 'under an hour'
  if (hours >= 48) return `${Math.round(hours / 24)} days`
  const n = Math.round(hours)
  return n === 1 ? '1 hour' : `${n} hours`
}
