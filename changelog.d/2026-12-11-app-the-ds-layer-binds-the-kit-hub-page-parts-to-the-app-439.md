app: the ds layer binds the kit hub page parts to the app

- Added: `app/src/components/ds/` (`PageHeader`, `TabIntro`, `HubTabs`, `Segmented`, `RouteSegmented`, `RouteTabs`, `Section`, `Panel`, `Row`, `StatTile`, `StatRow`, `EmptyState`, `StatusPill`, `FilterMenu`, `hubForPath`, `hubKeyFor`). The parts draw with the kit hub page parts, so nothing is drawn twice. The header reads its title and icon from the rail and builds a flat tab row or a section row plus an item row.
- Added: `ds/ds.css`, the hub accent table (one colour per hub key from the categorical hue tokens), and `lib/hubKey.ts`, the pure table from rail route to hub key. `.oc-page` carries the key of the open path.
- Added: `needs you` in the kit `StatusPill` words, mapped to the warning tone.
- Added: `tests/dsLayer.test.mjs` (6 tests: the key of a path with the rail owner and without, the accent table covers every key and no key is a state hue, the ds files draw no class of their own, the header is fed from the rail, the page root carries the key, the index exports) and one kit test for the new word.
- Docs: DESIGN 12.130 records the comparison with the reference layer (same rules, kit parts kept) and what stays as it was.
- Adoption risk: low. No page changes and `HubHeader` and `StatRow` are untouched. The primary controls on a page now take the hub colour for their focus ring, the same default the kit already sets under a page that carries a hub key. Bundle: entry chunk 62.6 to 62.8 KB gzip, first load 153.6 to 153.7 KB (budgets 70 and 160).
