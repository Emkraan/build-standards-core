// The words of the collector notices (components/CollectorNotice.tsx). The verdicts are the server's, this only phrases them.
import { fullTime, relAgo } from './time.ts'

export interface MonitorRow {
  name: string
  updated: string | null
  /** Written by the server only when a schedule is configured. True: the source missed its last scheduled read. */
  lapsed?: boolean
}

export interface AnalysisStamp {
  generated_utc?: string
  /** Written by the server only when a schedule is configured. True: too old for this hour of the schedule. */
  synth_stale?: boolean
}

export interface CollectorLine {
  key: string
  title: string
  detail: string
}

export function collectorNotices(
  monitors: MonitorRow[] | null | undefined,
  board: AnalysisStamp | null | undefined,
  now: number = Date.now(),
): CollectorLine[] {
  const out: CollectorLine[] = []
  if (board?.synth_stale === true) {
    out.push({
      key: 'analysis',
      title: board.generated_utc ? `The Action Center analysis last ran ${relAgo(board.generated_utc, now)}` : 'The Action Center analysis has no run time',
      detail: 'New messages and tickets are not folded into the list until the analysis job runs again.',
    })
  }
  for (const m of monitors || []) {
    if (m.lapsed !== true) continue
    out.push({
      key: `monitor-${m.name}`,
      title: m.updated ? `${m.name} was last read ${relAgo(m.updated, now)}` : `${m.name} has no reading`,
      detail: `${m.updated ? `The last read was ${fullTime(m.updated)}. ` : ''}Nothing new from this source reaches the Action Center until its job runs again.`,
    })
  }
  return out
}
