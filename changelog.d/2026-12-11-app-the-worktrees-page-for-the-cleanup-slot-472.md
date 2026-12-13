app: the Worktrees page for the cleanup slot

- Added: the Worktrees item in Platform, Host and access (`/platform/host/worktrees`). It lists the last scan as the server sorted it (merged and safe, has work, idle), with Scan now and a Remove button per row, and Remove N merged for the safe rows.
- Safety: Remove sends the dry run first, shows what would be lost, asks for the folder names typed back and repeats the server's approval and counts. A refusal keeps the dialog open with the server's words. The page says Removed only after every row of the answer says ok. One row with work in it per request.
- Changed: with the slot off (a 404 from `GET /api/worktrees`) the item and the route are absent, and nothing else changes.
- Added: `tests/worktreesSlot.test.mjs` (7 tests), part of `npm test`.
- Docs: DESIGN 12.117.
- Adoption risk: low. App only, no route, no setting. Stacks on the worktree engine PR and the ds layer PR.
