// L2 of the ds layer: the one Segmented for every in page view switch, the kit HubSegmented. A count is always a Badge (never
// "(N)"), a label never wraps (it truncates with a tip, the row scrolls when it cannot fit). A third level is never a tab row:
// it becomes a Filters popover or a select.
import type { HubSegmentedProps, HubSegOption } from '@kit'
import { HubSegmented } from '@kit'

export type SegOption<T extends string> = HubSegOption<T>
export type SegmentedProps<T extends string> = HubSegmentedProps<T>

export const Segmented = HubSegmented

/** A Segmented whose options are routes: the value is the open route. */
export function RouteSegmented(props: SegmentedProps<string>) {
  return <HubSegmented {...props} />
}
