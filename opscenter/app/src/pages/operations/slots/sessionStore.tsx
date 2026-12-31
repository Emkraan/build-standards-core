// The Session database item: the session store slot. It exists only when the server answers (a 404 is off).
import SessionStore from '../../../components/SessionStore'
import { useSessionStore } from '../../../lib/sessionStoreData'
import { sessionStoreSlot } from '../../../lib/sessionStoreSlot'
import type { OperationsSlot } from './types'

export const SLOT: OperationsSlot = {
  section: 'host',
  key: 'session-store',
  label: 'Session database',
  useState: () => {
    const { data, error } = useSessionStore()
    return { on: sessionStoreSlot(data) === 'on', settled: !!data || !!error }
  },
  Body: SessionStore,
}
