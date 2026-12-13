debt page: suggestions, folded entries and the auto-curated list

- Added: the Debt and improvements page shows what the curation pass suggests for each entry (fold into another, looks finished, mentions a retired system, stale, status word not understood, duplicate id), each one click or dismissed for good. A row shows "N folded in", "in IMP-N" and a suggestion pill, and the entry card lists its folded entries and links to its parent.
- Added: the card actions Mark shipped, Withdraw, Fold into... (asks for the entry) and Undo last change, and an "Auto-curated this week" list with Undo on each entry the pass closed or folded on its own. The server already had these acts and the dismiss route, only the page lacked them.
- Changed: `GET /api/eng-backlog` is served by `eng_curate.items_with_hints`, the same rows plus each entry's `hints` and a `curation` block (`auto_week`, `generated_utc`). Existing fields are untouched.
- Added: 1 test in `server/modules/eng_curate_test.py` (hints on every row, the week log, counts unchanged), 19 pass. Type check and the 229 app tests pass. Not checked: the page in a browser.
- Adoption risk: low. With no hints and no folded entries the page looks as before apart from the new buttons.
