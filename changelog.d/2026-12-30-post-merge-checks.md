opscenter: a merged pull request keeps its pending check on the reviews page

- Added: `server/modules/post_merge_checks.py` and its slot `server/slots/post_merge.py`. A consumer that sets `OPSCENTER_POST_MERGE_PROVIDER` gets `GET /api/post-merge` and a card on the In progress tab with every check that can only run after a merge. A check needs an owner and a due date or a closer, a failed one stays until it is dealt with, and `sync` keeps one Action Center item for the checks that need a verdict.
- Added: tests for both states, in `server/modules/post_merge_checks_test.py` and `app/tests/postMerge.test.mjs`. With no provider no route is registered, nothing is imported, no file is created and the card is hidden.
- Added: the settings `OPSCENTER_POST_MERGE_PROVIDER`, `OPSCENTER_POST_MERGE_FILE`, `OPSCENTER_POST_MERGE_REPO`, `OPSCENTER_POST_MERGE_TZ` and `OPSCENTER_POST_MERGE_LINK`, and a design section on checks that run after the merge.
- Adoption risk: low. Off by default. A consumer opts in with a provider that supplies `authorize`, and runs `sync` on its own schedule.
