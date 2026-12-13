// L1 tabs of the ds layer: the hub tabs. The kit HubTabs: underline style, the selected tab carries the hub accent underline,
// a count is a Badge (neutral for a plain count, warning or danger for work waiting on me), live work is a spinner.
import type { HubItem, HubTabItem } from '@kit'
import { HubTabs } from '@kit'

/** A tab of a flat hub header: a hub item with the tone of its count Badge. */
export type HubTab = HubItem & Pick<HubTabItem, 'tone'>

export { HubTabs }
export type { HubTabItem } from '@kit'
