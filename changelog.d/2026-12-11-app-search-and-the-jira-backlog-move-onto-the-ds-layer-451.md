app: Search and the Jira backlog move onto the ds layer

- Changed: Search takes the ds `PageHeader` (the title and chip come from the rail) and draws one `Section` over a `Panel` per source, with the count in the head. A search that has not started and a search with no match are the illustrated ds `EmptyState`.
- Changed: the Backlog tab draws its summary as `StatRow` with `StatTile` children (the high priority count takes the danger tone while nonzero), its list as one `Section` over a `Panel`, and an empty backlog as the illustrated ds empty state. The backlog table falls to cards on a phone and its actions start at the left edge and wrap inside the card, where the move button used to spill out of it.
- Fixed: a long file path in a Search hit wraps (`overflow-wrap: anywhere`) and no longer widens the page past a 390 px phone.
- Added: two tests in `tests/dsPages.test.mjs`, and Search and Backlog join its migrated list.
- Docs: DESIGN 12.133 records the batch.
- Stacked on the Team pages change (v2.107.0). Adoption risk: low, no server, route or setting change and every label and route is the same. Verified: tsc, app tests 241 of 241, axe over Search (empty and with results) and Backlog in both themes with no critical or serious finding, 390 px screenshots of the three views in both themes with no horizontal overflow and no console errors. Bundle: entry chunk 65.3 KB gzip (budget 70), first load 154.6 KB (budget 160). Backlog was checked against a fixture tracker slot, a live tracker is `not checked: needs a tracker system`.
