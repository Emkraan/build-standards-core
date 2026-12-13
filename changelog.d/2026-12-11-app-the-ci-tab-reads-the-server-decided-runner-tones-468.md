app: the CI tab reads the server decided runner tones

- Added: `app/src/lib/runnerTones.ts` (`toneOf`, `toneHint`, `backupPill`). The `jobs queued` and `last state backup` tiles on the CI tab take their tone from `tones` of `GET /api/infra/runners`, with a word beside the number (`backing up`, `older than expected`, `reported a problem`) so a tone is never colour alone. The backup status pill follows `tones.backup`.
- Added: `tests/runnerTones.test.mjs` (4 tests: null state, on state, the pill fallback and the page source). It is part of `npm test`.
- Changed: with no `tones`, a null tone or an unknown word the tiles keep the neutral hue and the pill keeps its old rule, so an older server shows what it showed before.
- Docs: DESIGN 12.33.
- Adoption risk: low. App only, no route, no setting. Stacks on the runner tones PR and the ds layer PR.
