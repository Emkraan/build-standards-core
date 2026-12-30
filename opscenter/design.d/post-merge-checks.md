### Checks that can only run after the merge

A merged pull request leaves every page, so a check that needs the merge first (the first live run of a changed job, a dashboard value, an apply that adds columns) leaves no trace. `server/modules/post_merge_checks.py` keeps one entry per merged pull request until it has a verdict.

- **Slot.** `OPSCENTER_POST_MERGE_PROVIDER`. With it unset there is no route, no import, no file and no card. The provider's `authorize(headers, "postmerge.read")` opens `GET /api/post-merge`, and its optional `pr_url(repo, pr)` gives the link of an entry added with no address.
- **An entry must be able to end.** `add` refuses a check with no owner, or with neither a due date nor a closer (`cron:<job id>` or `workflow:<file>`). A job closer that is missing or disabled is refused at add time and flagged later if it stops. A job list that cannot be read is unknown, never dead.
- **What needs attention.** A failed check, one past its due date in `OPSCENTER_POST_MERGE_TZ`, one whose job closer is gone, and one with no due date that is two days old. `sync` keeps one Action Center item for the whole set. Its id comes from the set, so a new member is a new item, and a clean store closes it.
- **One writer.** The route only reads. The CLI writes under a file lock with an atomic replace. A store that cannot be read is an error with no count, is never drawn as empty and is never written over.
- **Card.** `PostMergeChecks` sits last on the In progress tab of the platform reviews, and its open checks count in that tab. A passed check leaves after a day.
- **Not here.** The schedule that runs `sync`, and the evidence behind a verdict, stay in the consumer.
