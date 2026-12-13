// EmptyState: compact by default (the kit EmptyNote, one line with a check icon, inside its Section). The large illustrated
// version is only for a page or tab that has nothing at all, and asks for it with `page`.
import { EmptyNote, IconCheck, EmptyState as KitEmptyState } from '@kit'
import type { ReactNode } from 'react'

export function EmptyState({
  title,
  body,
  action,
  page,
  icon,
}: {
  title: string
  body?: ReactNode
  action?: ReactNode
  page?: boolean | undefined
  icon?: ReactNode
}) {
  if (page) return <KitEmptyState title={title} body={body} action={action} icon={icon ?? <IconCheck />} pose="celebrate" />
  return <EmptyNote title={title} body={body} action={action} icon={icon} />
}
