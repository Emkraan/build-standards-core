// The Run now button of a scheduled job. Pure, so tests/jobRun.test.mjs can load it as it is.
// The button needs the cron pulse (POST /api/cron-pulse/<id>/run). A consumer without a scheduler has no such route,
// so the button is hidden there rather than shown and failing.

export interface RunNowButton {
  label: string
  loading: boolean
  disabledReason?: string
}

/** The button for a job, or null when the run route is not there. A paused job shows it disabled with the reason. */
export function runNowButton(job: { enabled: boolean }, pulseReady: boolean, running: boolean): RunNowButton | null {
  if (!pulseReady) return null
  return job.enabled
    ? { label: 'Run now', loading: running }
    : { label: 'Run now', loading: running, disabledReason: 'Paused in the scheduler, resume it first' }
}
