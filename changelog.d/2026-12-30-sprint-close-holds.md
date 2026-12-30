gates: the sprint close-out does not forget a hold

- Added: a ticket held on an open blocker with no Needs me ask wakes the close-out once per set of blockers and statuses, when the scanner's rows carry `open_blockers` (a list of `key`, `status`, `summary`).
- Added: a Needs me ask with no answer wakes it again every 3 days (`SPRINT_CLOSE_STALE_ASK_DAYS`), and an ask whose ticket left the scan is listed once.
- Adoption risk: low. A host with old unanswered asks gets one wake for them on the first pass. A scanner that sends no `open_blockers` changes nothing.
