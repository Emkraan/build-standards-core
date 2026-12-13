// The CI tab reads the tile tones the server decided (the `tones` object of GET /api/infra/runners, opscenter/DESIGN.md 12.33).
// The client applies no threshold. A missing `tones` (an older server) or a null tone means nothing to judge, so the tile keeps its
// neutral hue and carries no verdict word. Free of React so tests/runnerTones.test.mjs can load it as it is.

export type RunnerTone = 'success' | 'warning' | 'danger'

export interface RunnerTones {
  queue?: RunnerTone | null
  backup?: RunnerTone | null
}

const KNOWN = new Set<string>(['success', 'warning', 'danger'])

/** A tone the tile may use, or undefined when the server decided none or sent a word this app does not know. */
export function toneOf(tones: RunnerTones | null | undefined, key: keyof RunnerTones): RunnerTone | undefined {
  const t = tones?.[key]
  return typeof t === 'string' && KNOWN.has(t) ? t : undefined
}

const QUEUE_WORD: Record<RunnerTone, string> = { success: '', warning: 'backing up', danger: 'stuck' }
const BACKUP_WORD: Record<RunnerTone, string> = { success: '', warning: 'older than expected', danger: 'reported a problem' }

/** The words beside a tinted tile, so a tone is never colour alone. A healthy or unjudged tile says nothing extra. */
export function toneHint(key: keyof RunnerTones, tone: RunnerTone | undefined): string | undefined {
  if (!tone) return undefined
  const w = (key === 'queue' ? QUEUE_WORD : BACKUP_WORD)[tone]
  return w || undefined
}

/** The pill tone for the backup status: the server's verdict when it sent one, else the old rule (ok is green, anything else neutral). */
export function backupPill(tones: RunnerTones | null | undefined, status: string | undefined): RunnerTone | 'neutral' {
  return toneOf(tones, 'backup') ?? (status === 'ok' ? 'success' : 'neutral')
}
