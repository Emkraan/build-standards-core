// The hub key of a page: which identity accent it wears (the ds layer, opscenter/DESIGN.md 12.130). A pure function of the
// path and the rail route that owns it, with no imports, so the entry chunk can read it and a node test can load it as it is.

export type HubKey = 'action' | 'work' | 'reviews' | 'platform' | 'debt' | 'people' | 'team' | 'knowledge' | 'plans' | 'links' | 'search'

/** Rail route to hub key. Search has no rail entry, it is handled apart. */
export const HUB_KEYS: Readonly<Record<string, HubKey>> = {
  '/action': 'action',
  '/work': 'work',
  '/reviews': 'reviews',
  '/platform': 'platform',
  '/debt': 'debt',
  '/people': 'people',
  '/team': 'team',
  '/knowledge': 'knowledge',
  '/plans': 'plans',
  '/links': 'links',
}

/** The hub key of a path given the route of the rail entry that owns it (undefined when none does). '' when no hub owns the path. */
export function hubKeyOf(pathname: string, railTo: string | undefined): HubKey | '' {
  if (pathname === '/search' || pathname.startsWith('/search/')) return 'search'
  return (railTo && HUB_KEYS[railTo]) || ''
}
