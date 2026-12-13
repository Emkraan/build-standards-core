// PageHeader of the ds layer: the one header of every hub, drawn by the kit HubPageHeader. This part reads the hub from the
// route (so the title is exactly the rail label and the chip is the rail icon, never typed on a page) and builds the two tab
// levels from the hub's tabs or sections. Only an optional TabIntro may sit between it and the content.
import type { HubItem, HubSection } from '@kit'
import { HubPageHeader, HubTabIntro, hubPath } from '@kit'
import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { hubForPath } from './hubs'
import { RouteSegmented } from './Segmented'
import { type HubTab, HubTabs } from './Tabs'

export interface PageHeaderProps {
  /** One plain line saying what the hub is for. No dots as separators, no semicolons. */
  subtitle: string
  /** Page meta on the right: the updated time, a refresh, a primary action. */
  meta?: ReactNode
  /** The route the hub lives at, for example `/platform`. Not needed without tabs. */
  base?: string | undefined
  /** A flat hub with one tab row. */
  tabs?: readonly HubTab[] | undefined
  /** With `tabs`: the key of the index tab (its route is `base` itself). */
  indexKey?: string | undefined
  /** A hub with sections: L1 tabs are the sections, the open section's items are an L2 Segmented. */
  sections?: readonly HubSection[] | undefined
  section?: string | undefined
  item?: string | undefined
  onNavigate?: ((path: string) => void) | undefined
  overviewLabel?: string | undefined
  /** TabIntro or any muted line that belongs to the open tab. */
  children?: ReactNode
}

const seg = (k: string): string => encodeURIComponent(k)
function unseg(raw: string | undefined): string | undefined {
  if (raw === undefined) return undefined
  try {
    return decodeURIComponent(raw)
  } catch {
    return raw
  }
}

export function PageHeader({
  subtitle,
  meta,
  base = '/',
  tabs,
  indexKey,
  sections,
  section,
  item,
  onNavigate = () => {},
  overviewLabel = 'Overview',
  children,
}: PageHeaderProps) {
  const { pathname } = useLocation()
  const hub = hubForPath(pathname)
  if (!hub) throw new Error(`ds: PageHeader on ${pathname}, which no hub owns`)
  const root = base.replace(/\/+$/, '') || '/'
  const pre = root === '/' ? '' : root

  let l1: ReactNode = null
  let l2: ReactNode = null
  if (tabs) {
    const items = tabs.map((t) => ({ ...t, id: t.key === indexKey ? root : `${pre}/${seg(t.key)}` }))
    const cur = unseg(item)
    const value = items.find((t) => t.key === cur)?.id ?? items.find((t) => t.key === indexKey)?.id ?? items[0]?.id ?? ''
    l1 = <HubTabs label={`${hub.label} tabs`} items={items} value={value} onChange={onNavigate} />
  } else if (sections) {
    const shown = sections.filter((s, i) => s.items.length > 0 && sections.findIndex((o) => o.key === s.key) === i)
    const open = shown.find((s) => s.key === unseg(section))
    const sum = (list: readonly HubItem[]) => list.reduce((t, i) => t + (i.count ?? 0), 0)
    const items = [
      { id: root, key: '', label: overviewLabel },
      ...shown.map((s) => ({
        id: `${pre}/${seg(s.key)}`,
        key: s.key,
        label: s.label,
        count: sum(s.items) || undefined,
        live: s.items.some((i) => i.live) || undefined,
      })),
    ]
    l1 = (
      <HubTabs
        label={`${hub.label} sections`}
        items={items}
        value={open ? `${pre}/${seg(open.key)}` : root}
        onChange={(id) => {
          const sec = shown.find((s) => `${pre}/${seg(s.key)}` === id)
          onNavigate(sec ? hubPath(base, sections, sec.key) : id)
        }}
      />
    )
    if (open) {
      const options = open.items.map((i) => ({
        value: `${pre}/${seg(open.key)}/${seg(i.key)}`,
        label: i.label,
        count: i.count,
        live: i.live,
      }))
      const cur = options.find((o) => o.value === `${pre}/${seg(open.key)}/${seg(unseg(item) ?? '')}`)?.value ?? options[0]?.value ?? ''
      l2 = <RouteSegmented label={`${open.label} items`} options={options} value={cur} onChange={onNavigate} />
    }
  }

  return (
    <HubPageHeader hub={hub.key} icon={hub.icon} title={hub.label} subtitle={subtitle} meta={meta} tabs={l1} switcher={l2}>
      {children}
    </HubPageHeader>
  )
}

/** One muted line for the open tab, the place for a note such as "Updates write straight to the tracker". */
export function TabIntro({ children }: { children: ReactNode }) {
  return <HubTabIntro>{children}</HubTabIntro>
}
