// One file per optional Operations page (a slot): adding a slot adds a file here and edits no shared list, so two pull requests that
// each add a slot never conflict. Operations.tsx finds every file in this folder; sections.ts only receives the items that are on.
import type { ComponentType } from 'react'

/** The slot's tab: where it sits and what it is called. */
export interface SlotItem {
  section: string
  key: string
  label: string
}

export interface OperationsSlot extends SlotItem {
  /** A hook (the list of slots never changes at runtime): `on` once the server answers, `settled` once it answered or failed. */
  useState: () => { on: boolean; settled: boolean }
  Body: ComponentType
}
