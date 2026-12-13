### Page migration batch 1: Alerts, Tickets that need my call, Links, Team (parity item 3)

First batch of pages moved onto the ds layer of 12.130, Alerts and the ticket tab are tabs under a hub header and carry none. Links and Team are whole pages: Links keeps its own filter bar, Team takes the ds `PageHeader`.

- **What moved.** `Card` and `CardHead` became `Section` over `Panel`, the stat rows became `StatRow` with `StatTile` children, the alert kind became a `StatusPill` word, a view switch count became the `Segmented` count badge, and a loading or empty block is the ds `EmptyState` (compact by default, illustrated only with `page`).
- **Compared by function, then kept or taken.** Taken from the reference: the ticket table as cards on a phone, `disabledReason` on a busy action, the stat tiles as children of one row. Kept from the core: the wording of the page comments. The Routing tab waits for the change that pages its long lists, so the two do not touch the same lines.
- **Null and on state.** Links and Alerts read the state directory only and was checked against a fixture state tree. The ticket tab needs the tracker slot, its off state (the slot page) was captured and its on state is `not checked: needs the tracker slot on`.
- **Not changed.** No server, route, setting or data shape.
