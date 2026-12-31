ops center: an optional card that shows and runs the agent runtime update

- Added: an Agent update item on the Host and access page. It shows the installed version, whether an update is available (cached, refreshed by a detached job, and a failed check shows as failed, never as up to date), whether the local customisation is in place (only when `OPSCENTER_AGENT_UPDATE_PATCH_CHECK` is set) and the last after-update record.
- Added: an Update button that asks a confirm, is refused while another update, a restart or a compaction runs, and is refused while anything is running unless a second confirm sends `anyway`. The update runs detached and the card shows its log and exit result.
- Added: `agent_update_watch.py sync` raises Action Center items for an available update and for a missing customisation on 2 refreshes in a row. They close themselves and nothing starts an update.
- Added: `OPSCENTER_AGENT_UPDATE` (off by default) and the settings listed in `modules/agent_update.py`, with tests in `agent_update_test.py`, `agent_update_watch_test.py`, `optional_test.py` and `tests/agentUpdateSlot.test.mjs`.
- Adoption risk: low. With the flag off there is no route, no page and no file, so a consumer sees no change.
