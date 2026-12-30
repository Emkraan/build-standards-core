# Wake gates

Scheduled gate scripts (opscenter/DESIGN.md sections 2.6 and 12.3, items 21, 22 and 24). Each runs on the
scheduler, does its read with no model call, and wakes the agent only when there is something to do; an idle
tick costs nothing. Stdlib Python 3.9. Paths and tools are environment variables or arguments, never literals.

Wake gate contract: the last stdout line `{"wakeAgent": false}` skips the agent; anything else wakes it with
stdout as context. The scheduler honours a gate only when it exits 0, so a gate always exits 0. A gate that
guards a mutating job fails open (it wakes the agent with the error); a connector failure backs off through the
health file instead (wake on the Nth consecutive failure, then once per cooldown).

| Module | What it does | Config | Tests |
|---|---|---|---|
| `gatelib.py` | The contract in one place: `gate_silent`, `wake`, failure backoff with a health file, daily audit marker, the accumulate and drain model for inbound monitors (wake now only for an urgent item, otherwise drain at set hours), a subprocess helper that never raises, an env file reader, and the inbound files store hook | `GATE_STATE_DIR`, `GATE_DRAIN_HOURS`, `GATE_ENV_FILE` | `gatelib_test.py` |
| `cron_catalog_gate.py` | Wakes the model only when an enabled scheduled job has a name outside `<Area> - <what it does>` or no catalog description | `CRON_CATALOG_TOOL` | `cron_catalog_gate_test.py` |
| `backlog_group_gate.py` | Wakes the grouping session only when new open single backlog entries have arrived (3, or 1 after 48 hours) or a workstream over its size limit grew | `BACKLOG_GROUP_TOOL` | `backlog_group_gate_test.py` |
| `proposal_rewrite_gate.py` | Claims each docs proposal the owner sent back and wakes the rewrite agent; a claim older than 20 minutes is re-offered | `OPSCENTER_STATE_DIR` | `proposal_rewrite_gate_test.py` |
| `sprint_close_gate.py` | Runs the sprint evidence scanner (retried once after a pause on a failure) and wakes only on new evidence for an open ticket, a backlog or stranded ticket that picked up work, a parked ticket whose proof time passed, or an unapplied Needs me answer. A failing backlog, rollover or verify due pass alerts after two in a row | `SPRINT_CLOSE_SCANNER`, `SPRINT_CLOSE_RETRY_S`, `OPSCENTER_STATE_DIR` | `sprint_close_gate_test.py` |
| `plans_reconcile_gate.py` | Wakes for a plan tracker that is a skeleton, Behind, has every ticket Closed while still active, has not been written for `PLANS_QUIET_DAYS`, or has an open doc step after a doc was published (once per fingerprint, then one retry), adopts the work ticket linked to an intake, archives finished trackers | `OPSCENTER_PORT`, `OPSCENTER_STATE_DIR`, `PLANS_QUIET_DAYS`, `GATE_APPLIED`, `PLANS_TRACKER_DRIVER`, `TRACKER_SITE`, `PLANS_INTAKE_TYPE` | `plans_reconcile_gate_test.py` |
| `action_center_gate.py` | Wake gate for the Action Center analysis job: builds the same bundle the job reads, hashes it without noise (stamp, previous items, lookup errors, collector errors), wakes at most once per 30 minutes on a changed bundle, only after two hours for background chatter, retries a run that wrote nothing after 20 minutes (backs off to four hours after three rejections in a row), forces one daily audit wake, and fails open with backoff when the bundle will not build, raising one board item | `GATE_*` (paths, `GATE_PY`, `GATE_MIN_GAP_S`, `GATE_CHATTER_MAX_AGE_S`), `OPSCENTER_ROOT` | `action_center_gate_test.py` (8) |
| `sitrep.py` | The one daily message for the owner, no agent and no model call: what waits on the owner, read from the endpoints the sidebar badges use (Action Center items not handled or snoozed, review counts, builds waiting, knowledge, infrastructure problems, unacknowledged alerts and failing jobs). Exit 1 when the ops center cannot be read, so a dead ops center is never silent | `OPSCENTER_URL` or `OPSCENTER_PORT`, `SITREP_REVIEWS` | `sitrep_test.py` |
| `sitrep_prerun.py` | The pre-run block for an agent written morning brief: the consumer's health command first, then open Action Center items, what was resolved or ignored in the last 72 hours, and an optional live check of the references the state files and items name | `SITREP_HEALTH_CMD`, `SITREP_STATE_FILES`, `SITREP_REF_STATUS` | `sitrep_test.py` |
| `retro_row_gate.py` | Wake gate for the retro row drafter: runs `tracker/retro_row.py scan` and wakes the agent only when the owner's row on the newest retro page is blank and no draft exists; a failing scan backs off (an alert on the third failure, then daily) | the tracker parameters | `retro_row_gate_test.py` (2) |
| `inbound_score.py` | The noise filter for the inbound monitors: drops only what is provably mechanical (a listed automated sender with a routine subject, the owner's own chat messages, bots, self healing monitoring alerts), keeps everything else, and treats urgency words as always kept. Rules are a JSON file (`INBOUND_SCORE_CONFIG`); with none it drops almost nothing. Alert triage keeps a novel alert, a spike over its recorded maximum and a firing alert with no resolve | `INBOUND_SCORE_CONFIG` | `inbound_gates_test.py` |
| `inbound_mail_gate.py` | Wake gate for the inbound mail monitor: pulls once (the puller advances its checkpoint), spools the batch, accumulates what the scorer kept, wakes the agent only for an urgent item or a scheduled drain, backs off a failing puller | `GATE_MAIL_PULLER` (a command list), `GATE_MAIL_SPOOL`, `GATE_MAIL_SENTINELS` | `inbound_gates_test.py` |
| `inbound_chat_gate.py` | The same for chat: any number of sources (a platform's surfaces, a second platform), an optional source failing never blocks the rest, a persisted alert baseline for monitoring channels | `GATE_CHAT_SOURCES` (JSON), `GATE_CHAT_SPOOL`, `GATE_CHAT_BASELINE` | `inbound_gates_test.py` (17 tests for all three) |

`sprint_close_gate.py` also wakes for a ticket on a plain hold behind an open blocker (once per set of blockers and
statuses, from `open_blockers` rows of `key`, `status`, `summary`) and for a Needs me ask left unanswered for
`SPRINT_CLOSE_STALE_ASK_DAYS` days (3).

The scanner, the catalog tool and the tracker driver are slot code the consumer supplies; the gates call them as
subprocesses and treat a failure as a failure, never as nothing to do. `gatehelp.py` is test support.
