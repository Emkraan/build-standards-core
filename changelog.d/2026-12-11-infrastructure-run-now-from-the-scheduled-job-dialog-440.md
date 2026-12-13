infrastructure: Run now from the scheduled job dialog

- Added: the dialog of a scheduled job on Infrastructure has a Run now button. It posts to the existing `POST /api/cron-pulse/<id>/run` through the same helper as the watcher chips on Pull requests, and a toast says started, already running or queued, or why it could not start. A paused job shows the button disabled with the reason.
- Added: `lib/jobRun.ts`, the pure rule for the button, and 4 tests in `app/tests/jobRun.test.mjs` (wired into `npm test`).
- Changed: the button is hidden while the cron pulse is not available, so a consumer with no scheduler sees no button that would fail. The server route already accepted any job id, so there is no server change.
- Adoption risk: low. The dialog gains one button and one shared poll that the Scheduled jobs tab did not have before, the same 20 second poll the Reviews page already runs.
