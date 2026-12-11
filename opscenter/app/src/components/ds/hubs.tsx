// The hub registry of the ds layer: one record per rail hub, read from the navigation list so the page header title is
// exactly the rail label and the icon is the rail icon. The accent of a hub is its key on the page root (data-hub), the
// colour table lives in ds.css.
import { IconSearch } from '@kit'
import type { ReactNode } from 'react'
import { type HubKey, hubKeyOf } from '../../lib/hubKey'
import { navFor } from '../../shell/nav'

export type { HubKey }

export interface HubInfo {
  key: HubKey
  /** The rail label, the page title. */
  label: string
  /** The route of the hub. */
  to: string
  icon: ReactNode
}

/** The hub key of a path, '' when no hub owns it. */
export function hubKeyFor(pathname: string): HubKey | '' {
  return hubKeyOf(pathname, navFor(pathname)?.to)
}

/** The hub that owns a path (a rail hub or Search), or undefined for a path no hub owns. */
export function hubForPath(pathname: string): HubInfo | undefined {
  if (pathname === '/search' || pathname.startsWith('/search/')) return { key: 'search', label: 'Search', to: '/search', icon: <IconSearch /> }
  const n = navFor(pathname)
  const key = hubKeyOf(pathname, n?.to)
  return n && key && key !== 'search' ? { key, label: n.label, to: n.to, icon: n.icon } : undefined
}
