opscenter: tests for the protection model and the apply around it

- Added: 6 cases in `owner_protections_test.py` (a protection on the deleted thing itself, a lookalike name that is not a parent, a protection elsewhere that does not block, a wider kind that blocks before any lift, deletes with nothing above them, and only the needed protections lifted and restored).
- Added: 7 cases in `owner_roots_guard_test.py` (a failed apply still restores and raises the apply error, a restore failure wins and is logged, a restore failure after a failed apply reports both, an unreadable list fails closed without applying, a blocking protection stops the apply before any lift, and only a delete or a replace counts as a delete).
- Changed: tests only. No code, route or setting changes.
- Adoption risk: none. Stacks on the owner roots stack, merge its parts first.
