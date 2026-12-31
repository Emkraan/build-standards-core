hermes: the after-update record clears once the step is in place

- Fixed: `hermes/after-update/hermes_after_update.py` left its record at `attention` after the step had been put right by hand, because a run that found everything in place wrote nothing. That run now turns the record `ok` once and is quiet again after that.
- Added: a test in `tests/test_after_update.py` for a failed step that is later found in place.
- Adoption risk: none. A consumer with no record at `attention` sees no change.
