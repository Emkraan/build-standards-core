app: the Disk page for the cleanup slot

- Added: the Disk item in Platform, Host and access (`/platform/host/disk`). It shows the volume (used, pressure against the limits the server sent, eligible total, last clean) and one row per category with its policy, what is eligible and a Clean button.
- Safety: Clean sends the dry run first, shows what would go, asks for the category id typed back and shows the server's read back as the result. A refusal keeps the dialog open with the server's words. A category the config does not approve for cleaning, one whose scan failed and one with nothing eligible have no button and say why. The page says Cleaned only after every row of the answer says ok and warns when the read back scan still lists eligible items.
- Changed: with the slot off (a 404 from `GET /api/disk`) the item and the route are absent, and nothing else changes.
- Added: `tests/diskSlot.test.mjs` (9 tests) and a both states case in `tests/operations.test.mjs`, part of `npm test`.
- Docs: DESIGN 12.134.
- Adoption risk: low. App only, no route, no setting. Stacks on the disk cleanup slot PR and the ds layer PR.
