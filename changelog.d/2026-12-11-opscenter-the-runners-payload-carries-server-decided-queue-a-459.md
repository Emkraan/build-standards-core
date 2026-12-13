opscenter: the runners payload carries server decided queue and backup tones

- Added: `infra.runner_tones(fleet, now)` and a `tones` object on `GET /api/infra/runners` with `queue` and `backup`. The queue tone is `warning` above `INFRA_QUEUE_WARN_ABOVE` waiting runs (default 3). The backup tone is `danger` when the provider's backup status is not `ok`, `warning` when the latest snapshot is older than `INFRA_BACKUP_WARN_AFTER_H` hours (default 30) or its time cannot be read, `success` otherwise. A tone is `null` with nothing to judge (no runner repo, no provider `backup()`), so a client hides it. A bad limit keeps the default.
- Added: 7 tests in `server/modules/infra_test.py` for the null state, the provider state, both limits, a naive time and a bad setting. `tones` is an optional field of `RunnerFleet` in `app/src/pages/infra/types.ts`.
- Docs: DESIGN 12.33 and `SETTINGS.md` (two new settings).
- Not here: the CI tab keeps its current tiles. Reading `tones` there is a follow up that stacks on the app layer work.
- Adoption risk: low. The field is new and a client that ignores it behaves as before.
