// Review card actions. A card shows its main decision and the everyday buttons. Rare or emergency actions sit under
// More actions. The guide names every button the card shows, what the click does and when to click it.
import { Button } from '@kit'
import { type ReactNode, useState } from 'react'
import type { GuideRow } from '../lib/buttonGuide'

/** Secondary actions, folded under one toggle in the action column. */
export function MoreActions({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button size="sm" variant="ghost" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        {open ? 'Hide more actions' : 'More actions'}
      </Button>
      {open && <div className="rh-more">{children}</div>}
    </>
  )
}

/** What each button on this card does and when to click it. Folded, one row per button the card shows. */
export function ButtonGuide({ rows }: { rows: GuideRow[] }) {
  if (rows.length === 0) return null
  return (
    <details className="rh-brief-click">
      <summary>What each button does, and when to click it</summary>
      <div className="rh-grants-wrap">
        <table className="rh-grants rh-guide">
          <thead>
            <tr>
              <th>Button</th>
              <th>What it does</th>
              <th>When to click it</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label}>
                <td>
                  {r.label}
                  {r.more && <div className="rh-muted">under More actions</div>}
                </td>
                <td>{r.does}</td>
                <td>{r.when}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}
