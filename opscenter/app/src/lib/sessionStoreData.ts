// Data for the session database page: one live store for the status and the one write, which always carries the confirm.
import { createLiveStore } from './data'
import type { SessionStoreState } from './sessionStoreSlot'
import { SESSION_STORE_OFF } from './sessionStoreSlot'

const BASE = import.meta.env?.BASE_URL || './'

async function answer(res: Response, path: string): Promise<SessionStoreState> {
  const j = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((j as { error?: string }).error || `${path} -> ${res.status}`)
  return j as SessionStoreState
}

/** A 404 is the slot being off, never an error. */
export async function fetchSessionStore(): Promise<SessionStoreState> {
  const res = await fetch(`${BASE}api/session-store`, { cache: 'no-cache' })
  return res.status === 404 ? SESSION_STORE_OFF : answer(res, 'api/session-store')
}
export const useSessionStore = createLiveStore(fetchSessionStore, 30_000)

/** Stops the agent runtime, compacts the file and starts the runtime again. The server refuses without the confirm. */
export async function postSessionStoreCompact(): Promise<SessionStoreState> {
  const path = 'api/session-store/compact'
  const res = await fetch(`${BASE}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ confirm: true }) })
  return answer(res, path)
}
