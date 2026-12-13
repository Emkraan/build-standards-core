platform reviews: Mark ready for review on a parked draft, the live badge on shipped rows

- Added: `POST /api/platform-reviews/mark-ready`. It runs `gh pr ready` for one of the owner's own parked drafts and nothing else (no merge, no label, no check bypass). It re-reads the PR live and refuses a moved head (409), a closed or ready PR (409), a PR that is not the owner's (403) and bad input (400). `dry_run` answers what it would do and writes nothing, the write is read back and a draft that still reads as a draft is a 502, one `marked_ready` decision is logged with the words the confirm showed, and a second click on the same head is done with no second write.
- Added: a parked draft's hold carries `can_mark_ready` and `ready_says` (what merging would apply, from the changed files cached per head and the roots file. An unreadable list is said plainly). A live fix session takes the button away. A landed click hides the draft for 120 seconds so a stale list never flips the card back, and a lane note that still says draft reads as marked ready.
- Added: a shipped row carries the lane's `live` badge (`live`, `not_yet`, `unchecked`), trimmed. None when the lane has no verdict.
- Null default: with no `plan_repo` or `owner` the route is a 501 before anything is read.
- Added: `platform_reviews_mark_ready_test.py` (14 tests) and the new route in the 501 test of `server_test.py`.
- Adoption risk: low. Stacked on the plan-only and ready-reach change (pr_landing). The UI button comes in a separate change on the design layer branch.
