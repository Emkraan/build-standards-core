// The Disk item (DESIGN.md 12.134): the disk cleanup slot. It exists only when the server answers (a 404 is off).
import Disk from '../../../components/Disk'
import { useDisk } from '../../../lib/diskData'
import { diskSlot } from '../../../lib/diskSlot'
import type { OperationsSlot } from './types'

export const SLOT: OperationsSlot = {
  section: 'host',
  key: 'disk',
  label: 'Disk',
  useState: () => {
    const { data, error } = useDisk()
    return { on: diskSlot(data) === 'on', settled: !!data || !!error }
  },
  Body: Disk,
}
