// The Live tab's work feed: every moving piece in one list, read from GET api/now. The feed is a provider slot, so a 404 means the consumer
// has none and the part of the tab that draws it is hidden. The decisions are here so a test can load them without the browser.

export type NowState = 'needs_you' | 'running' | 'waiting' | 'stuck' | 'finished'

export const NOW_STATES: NowState[] = ['needs_you', 'running', 'waiting', 'stuck', 'finished']

export interface NowItem {
  id: string
  lane: string
  state: NowState
  title: string
  what: string | null
  next: string | null
  since: string | null
  links: { label: string; url: string }[]
  app: string | null
  repo: string | null
}

export interface NowFeed {
  fetched_utc: string
  states: { key: NowState; label: string }[]
  lanes: { key: string; label: string }[]
  counts: Record<NowState, number>
  lane_counts: Record<string, Record<NowState, number>>
  badge: { needs_you: number; stuck: number; running: number }
  items: NowItem[]
  truncated: number
  errors: { source: string; error: string }[]
}

export type NowFeedState = { configured: false } | ({ configured: true } & NowFeed)

export type NowMode = 'hidden' | 'loading' | 'list' | 'quiet'

/** hidden: no provider. loading: not read yet. quiet: nothing in any state and every lane answered. */
export function nowMode(feed: NowFeedState | null | undefined): NowMode {
  if (feed === null || feed === undefined) return 'loading'
  if (!feed.configured) return 'hidden'
  const any = feed.items.length > 0
  return any || feed.errors.length > 0 ? 'list' : 'quiet'
}

/** The state the control opens on: the one the address names when it is a known state, else the first with rows, else Needs me. */
export function openState(feed: NowFeed, asked: string | null): NowState {
  if (asked && (NOW_STATES as string[]).includes(asked)) return asked as NowState
  return NOW_STATES.find((s) => feed.counts[s] > 0) ?? 'needs_you'
}

/** Items of one state in one lane (every lane for ''), in the order the server sent them. */
export function nowRows(feed: NowFeed, state: NowState, lane: string): NowItem[] {
  return feed.items.filter((i) => i.state === state && (!lane || i.lane === lane))
}

/** The rows of one state grouped by lane, in lane order, so a long list stays readable. A lane the feed does not list is dropped. */
export function nowGroups(feed: NowFeed, state: NowState, lane: string): { lane: { key: string; label: string }; items: NowItem[] }[] {
  const rows = nowRows(feed, state, lane)
  return feed.lanes.map((l) => ({ lane: l, items: rows.filter((i) => i.lane === l.key) })).filter((g) => g.items.length > 0)
}

/** The Live tab count: what needs me plus what is stuck. Running and waiting work asks nothing of me. */
export function nowCount(feed: NowFeedState | null | undefined): number {
  return feed && feed.configured ? feed.badge.needs_you + feed.badge.stuck : 0
}

/** Only an address inside this app is a router link. Anything else is never drawn as one. */
export function appPath(value: string | null): string | null {
  return value && value.startsWith('/') && !value.startsWith('//') ? value : null
}
