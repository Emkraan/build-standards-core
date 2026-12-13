owner apply: lift the guard of a parent the plan writes under

- Added: guarded parent locks in `server/modules/owner_protections.py` and `owner_roots.py`. A provider with `guarded_writes(show)` and `guard_parent(rec)` lets a plan that adds or changes something under a guarded parent (a credential on a locked identity) have that one guard lifted for the apply and put back after, which a delete-only lift could not do. The plan card lists each lift before the click (`lock_lifts` and `lock_lift_lines`, shown on the owner card), and Apply lifts only a guard of a parent the card listed. A guard the plan manages itself is left to the plan, a guard above or beside the parent is never touched, and a delete and a write under one guard lift it once.
- Changed: a failed lock read while planning fails the plan, so a card never hides a lift. The lock list is read again after the restore, as before.
- Added: 17 tests in `server/modules/owner_roots_guarded_locks_test.py`.
- Docs: DESIGN 12.34 gains the guarded parent locks paragraph.
- Found on a real consumer: an identity credential could not be added because a read-only lock sat on the identity, and the apply failed with a scope locked error until the lock was lifted by hand.
- Adoption risk: low. Opt-in by the two provider hooks, and a provider without them behaves exactly as before. Stacked on the auth heal change.
