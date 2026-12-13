### Page migration batch 2: the Team pages (parity item 3)

Second batch of pages moved onto the ds layer of 12.130, stacked on batch 1 (12.131). The four Team tabs live under the hub header of batch 1 and carry none of their own.

- **What moved.** The same rules as 12.131: `Card` and `CardHead` became `Section` over `Panel`, stat rows became `StatRow` with `StatTile` children, the empty page is the illustrated ds `EmptyState` and an empty block is the compact one. A list tinted by a hue name (strengths green, watch amber, blocked blue) takes the state tone (`success`, `warning`, `info`), so the colour comes from the one table. The label above a block is now its `Section` heading, with the count and the filter box in the head.
- **Compared by function, then kept or taken.** Taken from the reference: every table falls to cards on a phone, the year tile on Member reviews is one interactive control, the stat tiles are children of one row. Kept from the core: the yearly review editor, its autosave and its steer boxes are unchanged, only the side cards around it moved. The card icons on the stat tiles are dropped, the tile carries the number and the label.
- **Null and on state.** With the people slot off the Team pages show the slot page, unchanged. With it on, the four routes were checked against a fixture state tree. A yearly review with a saved record is `not checked: needs a yearly review record`.
- **Not changed.** No server, route, setting or data shape. Search, Backlog and Routing are in their own changes.
