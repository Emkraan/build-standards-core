owner apply: bring main into a PR branch that is behind it

- Added: behind main handling in `server/modules/owner_roots.py`. A PR head behind origin/main used to plan main's own applies as deletes and the apply refused them with no cure. A provider with `update_branch(pr, head)` returning `(sent, detail)` or None lets the owner's own non-draft PR get main brought in before its first plan, once per head and only when git says the head is behind. A head that moved, a failed fetch, a head that cannot be compared or a provider answer of None plans as before, and a failure is logged and never stops the plan. `OWNER_ROOTS_NO_BRANCH_UPDATE=1` turns it off.
- Changed: a plan from a PR head records `behind_main` (`commits` and the `addresses` main declares and the head lacks). When the destroys are those objects the refusal says so and names the cure, update the branch and plan again. A destroy that is the PR's own keeps the plain refusal.
- Added: 11 tests in `server/modules/owner_roots_behind_main_test.py`.
- Docs: DESIGN 12.34 gains the behind main paragraph. New setting `OWNER_ROOTS_NO_BRANCH_UPDATE` in `SETTINGS.md`.
- Found on a real consumer: a prerequisite PR that was a few commits behind main showed main's own applies as deletes, and the owner had to update the branch by hand before the card could be applied.
- Adoption risk: low. Opt-in by the provider's `update_branch` hook, and a provider without it behaves exactly as before. Stacked on the guarded parent locks change.
