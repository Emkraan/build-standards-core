reviews: a card that left the merge queue names the check that failed

- Changed: a pull request thrown out of the merge queue said only to approve it again. The card now names the failed jobs and steps of its newest queue run, and says that approving again only helps when the failure was a one-off.
- Added: `live_truth.queue_failure`, cached like the other live facts. An unreadable run keeps the old wording.
- Adoption risk: low. A few more reads of the code host per card in that state.
