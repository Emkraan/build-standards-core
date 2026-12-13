opscenter: plan review flags, wrap up steps and the stuck plans badge

- Added: each live active tracker in `GET /api/plans` carries `review` (`closed_out`, `open_steps`, `quiet_days`, `wrap_up`, `stuck`, `waiting`) and a tracker with only documentation and ticket close steps left carries `wrap_steps`. The ticket close pattern follows the configured project keys.
- Added: `PLANS_GATE_STATE`, an optional state file where a consumer's reconcile job records how many times it handed a tracker to an agent. A tracker handed over twice and still flagged is Stuck when also stale (behind, a placeholder, or not written for 2 days) and Waiting when written recently, because its open steps wait on an outside event. With no file, or a missing or unreadable one, both are null.
- Added: `plans.stuck_slugs()` and `plans_stuck` on `GET /api/badges`. With no state file it answers an empty list without reading the plans folder, so the badge call costs nothing for a consumer with no reconcile job.
- Added: 15 tests in `server/modules/plans_test.py` (the flags, the null state, a missing and an unreadable file, Stuck, Waiting and the turn between them, Behind, a placeholder, wrap up with and without a real step, another project key) and 2 assertions in `server/modules/badges_test.py`.
- Docs: DESIGN 12 plans paragraph, `plans/plan-page.md` and `SETTINGS.md`.
- Adoption risk: low. Two new keys on an existing payload and one optional setting. A consumer that reads neither sees no change.
