// The Agent update item: the agent update slot. It exists only when the server answers (a 404 is off).
import AgentUpdate from '../../../components/AgentUpdate'
import { useAgentUpdate } from '../../../lib/agentUpdateData'
import { agentUpdateSlot } from '../../../lib/agentUpdateSlot'
import type { OperationsSlot } from './types'

export const SLOT: OperationsSlot = {
  section: 'host',
  key: 'agent-update',
  label: 'Agent update',
  useState: () => {
    const { data, error } = useAgentUpdate()
    return { on: agentUpdateSlot(data) === 'on', settled: !!data || !!error }
  },
  Body: AgentUpdate,
}
