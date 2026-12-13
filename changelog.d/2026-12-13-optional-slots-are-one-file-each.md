opscenter: optional slots are one file each, no shared list

- Changed: the server's optional modules are one small file each in `opscenter/server/slots/` and `optional.py` finds them, and the optional Operations pages (Worktrees, Disk) are one file each in `opscenter/app/src/pages/operations/slots/` and `Operations.tsx` finds them. Adding a slot now adds a file and edits no shared list, so two slot pull requests no longer conflict in `optional.py`, `Operations.tsx` or `sections.ts` (the fleet rule "Shared append-only files").
- Changed: the settings table reads a slot's settings from its descriptor file, so no setting drops out of `SETTINGS.md`.
- Added: tests for the descriptor discovery on both sides and for the settings inventory reading a descriptor.
- Adoption risk: low. The same settings turn on the same modules, and the registered names are the same (now returned in name order).
