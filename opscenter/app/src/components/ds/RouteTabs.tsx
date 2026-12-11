// RouteTabs: the second level of a hub whose views are routes (Reviews > a platform > Needs me, In progress, ...). It is the
// one Segmented, bound to the address, so deep links and reload keep the open view. A third level never becomes tabs, it is a
// FilterMenu or a select. A count is a Badge, a live view shows the live mark.
import { useLocation, useNavigate } from 'react-router-dom'
import type { TabDef } from '../Tabs'
import { activeTab } from '../Tabs'
import { Segmented } from './Segmented'

export type { TabDef }

export function RouteTabs({ tabs, label = 'Views' }: { tabs: TabDef[]; label?: string }) {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  // A bare hub path shows its first view, the same default the pages render.
  const current = activeTab(tabs, pathname) ?? tabs[0]
  return (
    <Segmented
      label={label}
      value={current?.to ?? ''}
      onChange={(to) => {
        if (to !== pathname) navigate(to)
      }}
      options={tabs.map((t) => ({ value: t.to, label: t.label, count: t.n, live: t.live }))}
    />
  )
}
