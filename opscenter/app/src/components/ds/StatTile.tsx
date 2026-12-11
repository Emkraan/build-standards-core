// StatTile and StatRow of the ds layer: the kit hub landing tile and its row, for a page that wears a hub accent and passes
// tiles as children (a tile can be a link, a filter button or plain). The other row, `components/StatRow.tsx`, takes a list
// of stats and draws the same tile with the page chrome of the shell, and stays the row of the pages not yet on the ds layer.
import { HubStatRow, HubStatTile } from '@kit'
import type { HubStatTileProps } from '@kit'

export const StatTile = HubStatTile
export const StatRow = HubStatRow
export type StatTileProps = HubStatTileProps
