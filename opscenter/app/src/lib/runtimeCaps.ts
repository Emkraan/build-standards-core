// What the runtime slot can do, read from the `runtime` object of GET /api/tackle. The session picker (Plans Follow up) shows only
// when the runtime declared the optional `sessions` verb. A missing runtime, a missing flag or a malformed answer is off.
export interface RuntimeCaps {
  sessions: boolean
}

export const RUNTIME_OFF: RuntimeCaps = { sessions: false }

export function runtimeCaps(body: unknown): RuntimeCaps {
  const rt = (body as { runtime?: { configured?: unknown; sessions?: unknown } } | null | undefined)?.runtime
  if (!rt || rt.configured !== true) return RUNTIME_OFF
  return { sessions: rt.sessions === true }
}

/** True when the Follow up button opens the picker instead of starting a new session at once. */
export const pickerOn = (caps: RuntimeCaps | null | undefined): boolean => caps?.sessions === true
