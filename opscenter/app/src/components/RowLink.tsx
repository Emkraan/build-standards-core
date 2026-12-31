import type { ReactNode } from 'react'

/** A ticket key or parent name: a link when the row carries an address, plain text when it does not (an empty href reopens this app). */
export function RowLink({ href, className, title, children }: { href?: string | null; className?: string; title?: string; children: ReactNode }) {
  if (!href)
    return (
      <span className={className} title={title}>
        {children}
      </span>
    )
  return (
    <a className={className} href={href} target="_blank" rel="noreferrer" title={title}>
      {children}
    </a>
  )
}
