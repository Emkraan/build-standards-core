team: the run ledger gets the shared filter bar and a row cap

- Added: `components/FilterBar.tsx` and `lib/tableFilters.ts`, a list filter bar with search (F), facet dropdowns with live counts, Show only chips, removable pills, Clear all and an N of M line. OR inside a facet, AND across facets, the state in the URL.
- Changed: the Team run ledger replaces its single text box with the bar (engineer and sprint facets, low completion and high carryover chips) and shows the newest 20 rows. Show all lifts the cap and so does any active filter, so a match on an older run is never hidden. The ledger rows are now sorted newest first before the cap is applied.
- Added: 7 node tests in `app/tests/tableFilters.test.mjs` (6 on the filter logic, 1 on the ledger wiring), wired into `npm test`. DESIGN 12.49 describes the bar.
- Adoption risk: low. A ledger of 20 rows or fewer looks as before apart from the bar. The `tp-filter` style stays for the performance page.
