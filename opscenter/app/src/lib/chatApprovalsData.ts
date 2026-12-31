// Data for the chat approvals panel: one live store for the list and the one write. A 404 is the feature being off, never an error.
import { createLiveStore } from './data'
import type { Waiting, WaitingAnswer, WaitingResult, WaitingState } from './chatApprovals'

const BASE = import.meta.env?.BASE_URL || './'

export const WAITING_OFF: WaitingState = { configured: false }

export async function fetchWaiting(): Promise<WaitingState> {
  const res = await fetch(`${BASE}api/chat-approvals`, { cache: 'no-cache' })
  if (res.status === 404) return WAITING_OFF
  if (!res.ok) throw new Error(`api/chat-approvals -> ${res.status}`)
  return { configured: true, ...((await res.json()) as Waiting) }
}

// A request waits on me while I am away from the page, so this reads every 5 seconds while the tab is shown.
export const useWaiting = createLiveStore(fetchWaiting, 5_000)

/** The answer always names one request and the digest of what was shown. The server refuses it when that is no longer what waits. */
export async function postWaitingAnswer(body: WaitingAnswer): Promise<WaitingResult> {
  const path = 'api/chat-approvals/answer'
  const res = await fetch(`${BASE}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error((j as { error?: string }).error || `${path} -> ${res.status}`)
  return j as WaitingResult
}
