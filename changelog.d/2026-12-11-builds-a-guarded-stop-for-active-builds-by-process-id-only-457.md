builds: a guarded Stop for active builds, by process id only

- Added: `POST /api/active-builds/stop`, present only when the builds provider has `stop_build(id)`. It authorises `active-builds.stop` (read never grants it), re-reads the source live and fails closed on an unreadable one, answers a dry run by default, needs the typed build title and an approval bound to the row as read now, reads the result back before saying `stopped`, and writes one audit line per attempt.
- Added: `server/modules/procstop.py`, the helper a provider uses to stop by recorded process id: it re-reads the process table, checks the command line with the provider's own test, signals the id and its direct children, and refuses on an empty table or a reused id. No name pattern kill.
- Added: a row carries `stoppable`, true only when the provider says so.
- Tests: 9 in `server/optional_test.py` (dry run, authorisation, typed title and approval, a restarted build, read back, a failed provider, unmarked and ended builds, an unreadable source, no route without the method) and 5 in `server/modules/procstop_test.py`.
- Docs: DESIGN 12.94 describes the route in place of the held back note.
- Adoption risk: none without `stop_build`. A consumer opts in by adding the method and marking rows `stoppable`.
