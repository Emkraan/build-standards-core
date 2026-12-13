pr landing: plan-only cards and the reach of marking a draft ready

- Added: `pr_landing.plan_only`, for an engineer PR held only by the plan gate. The card asks for Let the plan run, says it is not a PR approval and that nothing merges, names the one risk (the plan job runs from the PR's own branch), and carries `plan_only: true`. A PR the review lane escalated is unchanged.
- Added: `pr_landing.ready_reach` and `ready_says`, the plain words a Mark ready for review confirm shows: which roots a merge would apply once a parked draft is ready, from the PR file list and the roots file alone. An unreadable file list is said plainly, never treated as nothing to warn about, and the text never says the click merges anything.
- Added: `identity_appliers`, `identity_prefix` and `app_infra_pattern` in the landing config. None set is the null default: no root is read from an app folder and no change is called an identity change. `shared_modules` and `apply_tier` apply as before.
- Added: 7 tests in `pr_landing_test.py`.
- Adoption risk: none. Nothing calls the new functions until a platform review page uses them.
