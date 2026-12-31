// What a forced restart cuts off, as lines for its confirm. Free of React and the data layer, so tests/runtimeForce.test.mjs loads it as it is.
export interface CutItem {
  kind: string
  label: string
  where?: string
}

/** Only work inside the runtime's gateway is cut. An unread list is a warning, never "nothing". */
export function cutLines(busy: CutItem[] | null | undefined, name: (kind: string) => string): string[] {
  if (!busy) return ['The running work could not be read, so this may cut off work that is not listed here.']
  const cut = busy.filter((b) => b.where === undefined || b.where === 'gateway')
  if (!cut.length) return ['Nothing that this would cut off is running right now.']
  const lines = cut.slice(0, 6).map((b) => `${name(b.kind)} "${b.label.replace(/^Subagent: /, '')}"`)
  return [`This cuts off ${cut.length} running item${cut.length === 1 ? '' : 's'}:`, ...lines, ...(cut.length > 6 ? [`and ${cut.length - 6} more`] : [])]
}
