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

/** The board address the data carries, or null when it carries none that a browser could open (a placeholder host has no dot). */
export function boardUrl(raw: unknown): string | null {
  if (typeof raw !== 'string') return null
  try {
    const u = new URL(raw)
    const real = u.hostname === 'localhost' || (u.hostname.includes('.') && !u.hostname.includes('_'))
    return real && (u.protocol === 'https:' || u.protocol === 'http:') ? u.href : null
  } catch {
    return null
  }
}
