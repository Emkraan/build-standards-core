// The names of the tools a consumer works in (DESIGN.md 12.72). Free of React and import.meta, so a node test can load it.
// Every user visible text takes its tool name from lib/config.ts, never from a literal (tests/toolNames.test.mjs guards that).
export const DEFAULT_TRACKER_NAME = 'Jira'
export const DEFAULT_CHANGES_NAME = 'JSM'
export const DEFAULT_DOCS_NAME = 'Confluence'
/** The connector behind the default tracker, named only by the token hint. */
export const DEFAULT_CONNECTOR = 'Atlassian'

/** A build time name: the trimmed value on one line, or the default when it is unset, blank or not text. */
export function toolName(raw: unknown, fallback: string): string {
  const name = typeof raw === 'string' ? raw.replace(/\s+/g, ' ').trim() : ''
  return name || fallback
}

/** A link under a consumer's own base address, or null when the base is unset or not a real address, or there is no id. */
export function itemUrl(base: unknown, id: unknown): string | null {
  const root = webUrl(typeof base === 'string' ? base.trim() : base)
  const key = typeof id === 'string' || typeof id === 'number' ? String(id).trim() : ''
  return root && key ? `${root.replace(/\/+$/, '')}/${encodeURIComponent(key)}` : null
}

/** An address a browser could open, or null (a placeholder host has no dot). */
export function webUrl(raw: unknown): string | null {
  if (typeof raw !== 'string') return null
  try {
    const u = new URL(raw)
    const real = u.hostname === 'localhost' || (u.hostname.includes('.') && !u.hostname.includes('_'))
    return real && (u.protocol === 'https:' || u.protocol === 'http:') ? u.href : null
  } catch {
    return null
  }
}

/** The board address the data carries, or null when it carries none that is real. */
export const boardUrl = webUrl
