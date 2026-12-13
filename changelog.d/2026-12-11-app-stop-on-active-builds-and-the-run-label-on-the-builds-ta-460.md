app: Stop on active builds and the run label on the Builds tab

- Added: a Stop button on an Active builds row, drawn only when the row is `stoppable` and running or stuck, so a consumer with no builds provider or no `stop_build` sees nothing new. It asks the server for a dry run, shows a confirm dialog that wants the build title typed, sends the approval from that plan, and reports the read back (stopped, not confirmed, or could not read the source) instead of trusting the signal.
- Added: the Builds tab shows a run's `label` as a pill when it differs from the pipeline name, and nothing when it is absent or the same.
- Added: `lib/runLabel.ts`, and `canStop`, `stopRequest` and `stopResultText` in `lib/activeBuilds.ts`.
- Tests: 4 new in `tests/activeBuilds.test.mjs` (Stop drawn only for a stoppable running or stuck row, dry run then typed confirm body, read back wording, run label rule), and the old no-write-path guard now holds the panel to exactly one write function behind `canStop`. 21 pass.
- Docs: DESIGN 12.94 describes the button and the label.
- Stacked: on the guarded Stop route branch and on the ds layer branch. The run label needs the builds label change to show anything, and without it the Builds tab looks as before.
- Adoption risk: none without `stop_build`.
