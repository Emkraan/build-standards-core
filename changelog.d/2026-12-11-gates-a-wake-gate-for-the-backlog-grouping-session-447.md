gates: a wake gate for the backlog grouping session

- Added: `opscenter/gates/backlog_group_gate.py` runs `eng_curate.py pending` and wakes a model only when its `wake` verdict is true (3 new open single entries, or 1 once the last pass is 48 hours old, or an oversized workstream that grew). Quiet ticks cost no model run. The candidate list goes to `<GATE_STATE_DIR>/backlog-group-pending.json` and the wake text names the new ids.
- Added: a failing tool or output without a `wake` field stays silent for three runs and then wakes once a day with the error, the same back-off as the other gates. `BACKLOG_GROUP_TOOL` overrides the script path.
- Added: 5 tests in `gates/backlog_group_gate_test.py` (quiet, wake with the file, the third failure, no verdict, streak reset) and a row in `gates/README.md`.
- Remaining: the `pending` command itself is in the curation pull request, so this gate wakes only once that is merged.
- Adoption risk: low. Nothing runs until a consumer creates the scheduled job behind it.
