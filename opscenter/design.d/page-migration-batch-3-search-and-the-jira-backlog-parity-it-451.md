### Page migration batch 3: Search and the Jira backlog (parity item 3)

Third batch of pages on the ds layer, stacked on batch 2 (12.132). Search is a whole page with its own header, the backlog is a tab under the Work tracking hub header.

- **What moved.** The same rules as 12.131 and 12.132. Search takes the ds `PageHeader`, which finds its hub from the route, and one `Section` over a `Panel` per source. The backlog summary is a `StatRow` of `StatTile` children and its list is one `Section` over a `Panel`.
- **Compared by function, then kept or taken.** Taken from the reference: the backlog table as cards on a phone, the page empty state for a search that has not started. Kept from the core: the search box, the source filter, the file viewer modal and the add and move flows are unchanged.
- **Two small fixes found on the way.** A long file path in a hit widened the whole page on a phone, it now wraps. The move button of a backlog card spilled out of the card, its actions now start at the left and wrap.
- **Null and on state.** Search reads the state directory and was checked empty and with results. The backlog needs the tracker slot, it was checked against a fixture slot and a live tracker is `not checked: needs a tracker system`.
- **Not changed.** No server, route, setting or data shape. The Routing tab waits for the change that pages its long lists.
