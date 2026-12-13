builds: a run label, a release landed check and a conditional run list read

- Added: `main_labels` in the builds config names a run on main of a pipeline, and every run in the feed carries `label`, so a workflow that is a production apply on main and a trial on a branch no longer reads as one thing.
- Added: `release_landed` in the builds config, a built in landed reader for a product shipped as a tagged release: the newest release against the version file on main, with a `pending` line when main is ahead and the read errors named in the block.
- Changed: the run list of each workflow is read with `If-None-Match` and a 304 replays the cached list, under one lock because the feed reads from four threads. A non 200 answer never replaces the cached list.
- Added: 3 tests in `server/modules/builds_test.py` (the label on main and on a branch, the 304 replay and the error that keeps the cached list, the release check with a failed read), and the fake host in that file now answers a conditional run list read.
- Docs: DESIGN 12.20a.
- Adoption risk: low. With none of the new keys set the feed is unchanged apart from the extra `label` field and fewer billable reads.
