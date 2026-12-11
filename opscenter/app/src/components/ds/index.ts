// The ds layer: the parts a hub page is built from, bound to this app (the rail, the router, the hub accent table).
// The drawing is the kit hub page parts (kit/src/hubpage, the hp- classes). This folder adds what only the app knows:
// which hub owns a path, the title and icon from the rail, and the accent colour of each hub (ds.css).
import './ds.css'

export { EmptyState } from './EmptyState'
export type { FilterMenuOption } from './FilterMenu'
export { FilterMenu } from './FilterMenu'
export type { HubInfo, HubKey } from './hubs'
export { hubForPath, hubKeyFor } from './hubs'
export { PageHeader, TabIntro } from './PageHeader'
export { Panel, Row } from './Panel'
export type { TabDef } from './RouteTabs'
export { RouteTabs } from './RouteTabs'
export { Section } from './Section'
export type { SegOption } from './Segmented'
export { RouteSegmented, Segmented } from './Segmented'
export { StatRow, StatTile } from './StatTile'
export { STATUS_WORDS, StatusPill, statusTone } from './StatusPill'
export type { HubTab } from './Tabs'
export { HubTabs } from './Tabs'
