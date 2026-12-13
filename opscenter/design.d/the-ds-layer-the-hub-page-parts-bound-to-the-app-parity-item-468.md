### The ds layer: the hub page parts bound to the app (parity item 3)

The kit carries the hub page parts (`kit/src/hubpage`, the `hp-` classes of `kit.css`, ops-center-layout rule 22). The app now binds them in
`app/src/components/ds/` so a page is built from one set of parts and one header, and a consumer page that was written against the reference
`ds` layer ports with its imports unchanged. Compared by function with the reference layer before porting: the reference `ds.css` and the kit
hub page rules are the same rules (93 selectors compared, no difference in a single declaration), the kit parts are the better ones because they
take the link from the shell context instead of the router and the hub accent from a map, so the core keeps the kit drawing and the app adds only
what the kit cannot know.

- **What the app adds.** `PageHeader` reads the hub from the route (`hubForPath`, from the rail list), so the title is the rail label and the chip
  is the rail icon, then builds the two tab levels from a flat `tabs` list or from `sections` (a hub with sections gets an Overview tab, one tab
  per section with a count and a live mark, and a segmented row of the open section's items). `RouteTabs` is the second level bound to the address.
  `lib/hubKey.ts` is the pure table from rail route to hub key, `components/ds/ds.css` is the accent table (`[data-hub='work']` and the rest, built
  from the categorical hue tokens only, so it follows light and dark and holds contrast in both). The key of the open path is set on `.oc-page`
  in `App.tsx`, and an extension page or any path no rail entry owns sets none, so the app accent stays.
- **What stays as it was.** `HubHeader` and `StatRow` (`components/`) are untouched and every existing page keeps drawing with them. The `ds`
  `StatRow` takes tiles as children (a tile can be a link, a filter button or plain) and draws the kit `hp-stat` tile, so it does not share a class with the
  shell `ds-stat` row. Page migrations follow in batches and each one replaces a `HubHeader` call with `PageHeader`.
- **Accent rules.** Accent is identity, never state. It shows in the header chip, the selected level one tab, Section markers, stat tile chips, the
  focus ring of the page controls and one faint header wash, and nowhere else. Red, amber and green stay state tones, and no hub is a pure state hue
  (`tests/dsLayer.test.mjs`).
- **One word added to the kit.** `StatusPill` maps `needs you` to the warning tone, the one reference word the kit lacked.
- **Not changed.** Tokens (`tokens/`) are the core's. No server, route or setting changes.
