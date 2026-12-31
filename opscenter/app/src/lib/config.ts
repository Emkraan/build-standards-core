// Build time parameters of the app (local/params.json, passed to the build as VITE_ variables).
// A value that is not set falls back to a neutral default, never to an estate name.
import type { NavLayout } from './navLayout'
import { parseNavLayout } from './navLayout'
import { DEFAULT_CHANGES_NAME, DEFAULT_DOCS_NAME, DEFAULT_TRACKER_NAME, itemUrl, toolName } from './toolNames'

export const PRIMARY_REPO: string = import.meta.env.VITE_PRIMARY_REPO ?? 'owner/primary'
export const APP_SUBTITLE: string = import.meta.env.VITE_APP_SUBTITLE ?? ''
export const prUrl = (n: number | string | null): string => `https://github.com/${PRIMARY_REPO}/pull/${n}`
// The rail layout: labels, order, flat or grouped (lib/navLayout.ts, opscenter/DESIGN.md 12.72). Unset is the default flat rail.
export const NAV_LAYOUT: NavLayout = parseNavLayout(import.meta.env.VITE_NAV)
/** A page title is its rail label (ops-center-layout rule 22), so a consumer label from VITE_NAV renames both. */
export const pageTitle = (route: string, label: string): string => NAV_LAYOUT.labels[route] ?? label
// What the pages call the work tracker, the change desk and the documentation home. Plain text, one short name each.
export const TRACKER_NAME: string = toolName(import.meta.env.VITE_TRACKER_NAME, DEFAULT_TRACKER_NAME)
export const CHANGES_NAME: string = toolName(import.meta.env.VITE_CHANGES_NAME, DEFAULT_CHANGES_NAME)
export const DOCS_NAME: string = toolName(import.meta.env.VITE_DOCS_NAME, DEFAULT_DOCS_NAME)
// Where one ticket and one documentation page open: the key or page id is added to the address. Unset draws plain text, never a dead link.
export const ticketUrl = (key: unknown): string | null => itemUrl(import.meta.env.VITE_TRACKER_URL, key)
export const docPageUrl = (id: unknown): string | null => itemUrl(import.meta.env.VITE_DOCS_URL, id)
/** The token hint names the default tracker's own connector, so a consumer on another tracker does not see it. */
export const DEFAULT_TRACKER: boolean = TRACKER_NAME === DEFAULT_TRACKER_NAME
export { DEFAULT_CONNECTOR } from './toolNames'
