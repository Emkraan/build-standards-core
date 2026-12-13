gates: the plans reconcile and sprint close gates cover more stale shapes

- Added: `plans_reconcile_gate.py` also wakes for a tracker whose tickets are all Closed while it is active, one not written for `PLANS_QUIET_DAYS` (default 7), and one with an open doc step after a doc was published (read from `approve-applied.jsonl`, `GATE_APPLIED` to move it). They come from the tracker fields the Plans API already sends, and a server `review` block wins when one is sent. The wake text lists every reason. A tracker that is only a skeleton or Behind keeps the fingerprint it had.
- Added: `sprint_close_gate.py` also wakes for a backlog ticket (in no sprint) or a ticket stranded in a future or closed sprint that picked up work, and for a parked ticket whose proof time passed, from `backlog_changed`, `rollover_changed` and `verify_due_new` of the scanner payload. A failing backlog, rollover or verify due pass alerts after two in a row.
- Changed: a failed scan is retried once after `SPRINT_CLOSE_RETRY_S` seconds (default 20) before it counts, and the alert keeps the tail of stderr.
- Added: 7 tests in `plans_reconcile_gate_test.py` and 5 in `sprint_close_gate_test.py`. The gates README names the new rules.
- Not ported here: the change request scan and the proof run start of the sprint gate, which depend on consumer scripts.
- Adoption risk: low. A scanner that does not send the new payload fields, and a Plans API without ticket status or mtime, behave as before.
