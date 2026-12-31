// Data for the agent update page: one live store for the status, and the two writes. The update always carries the confirm, and a
// refusal keeps its kind and its list so the page can ask the second question.
import { createLiveStore } from './data'
import type { AgentUpdateState } from './agentUpdateSlot'
import { AGENT_UPDATE_OFF } from './agentUpdateSlot'

const BASE = import.meta.env?.BASE_URL || './'
const PATH = 'api/agent-update'

/** A refusal from the server. kind busy has an override (the second confirm), the other kinds have none. */
export class AgentUpdateRefused extends Error {
  kind: string
  busy: string[]
  unreadable: boolean
  constructor(message: string, kind: string, busy: string[], unreadable: boolean) {
    super(message)
    this.kind = kind
    this.busy = busy
    this.unreadable = unreadable
  }
}

async function send(body: Record<string, unknown>): Promise<AgentUpdateState> {
  const res = await fetch(`${BASE}${PATH}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = (await res.json().catch(() => ({}))) as AgentUpdateState & { error?: string; kind?: string; busy?: string[]; unreadable?: boolean }
  if (res.status === 409 && j.kind) throw new AgentUpdateRefused(j.error || 'refused', j.kind, j.busy ?? [], !!j.unreadable)
  if (!res.ok) throw new Error(j.error || `${PATH} -> ${res.status}`)
  return j
}

/** A 404 is the slot being off, never an error. */
export async function fetchAgentUpdate(): Promise<AgentUpdateState> {
  const res = await fetch(`${BASE}${PATH}`, { cache: 'no-cache' })
  if (res.status === 404) return AGENT_UPDATE_OFF
  const j = (await res.json().catch(() => ({}))) as AgentUpdateState & { error?: string }
  if (!res.ok) throw new Error(j.error || `${PATH} -> ${res.status}`)
  return j
}
export const useAgentUpdate = createLiveStore(fetchAgentUpdate, 30_000)

/** Restarts the agent gateway and cuts off running chats. The server refuses without the confirm, and while anything runs unless anyway is true. */
export const postAgentUpdate = (anyway: boolean) => send({ action: 'update', confirm: true, anyway })

/** Starts the background check now. */
export const postAgentUpdateCheck = () => send({ action: 'check' })
