// The Worktrees item (DESIGN.md 12.35): the worktree cleanup slot. It exists only when the server answers (a 404 is off).
import Worktrees from '../../../components/Worktrees'
import { useWorktrees } from '../../../lib/worktreesData'
import { worktreeSlot } from '../../../lib/worktreesSlot'
import type { OperationsSlot } from './types'

export const SLOT: OperationsSlot = {
  section: 'host',
  key: 'worktrees',
  label: 'Worktrees',
  useState: () => {
    const { data, error } = useWorktrees()
    return { on: worktreeSlot(data) === 'on', settled: !!data || !!error }
  },
  Body: Worktrees,
}
