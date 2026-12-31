// The person picker card shared by the People pages (1:1 Board, This cycle, Member reviews,
// Yearly review): a kit Card with the kit Avatar, raised with .is-selected when picked, never an
// edge bar. The name is the button. Nested controls stop propagation themselves.
import type { CategoricalHue } from '@kit'
import { Avatar, Card } from '@kit'
import type { ReactNode } from 'react'
import './people.css'

export function PersonCard({
  name,
  sub,
  aside,
  children,
  selected,
  tone,
  dim,
  onPick,
}: {
  name: string
  sub?: ReactNode
  /** Right column: a count, a badge or a mark. */
  aside?: ReactNode
  /** Extra rows under the subtitle (progress, a nested button). */
  children?: ReactNode
  selected: boolean
  /** Status wash (for example a meeting in progress). Ignored while selected. */
  tone?: CategoricalHue
  /** Quieter card (a meeting that is already over). */
  dim?: boolean
  onPick: () => void
}) {
  // The name is the real button and its click bubbles to the card, so the whole card stays clickable and a
  // nested button (Schedule) or tip is never inside another button.
  return (
    <Card
      interactive
      selected={selected}
      tone={selected ? undefined : tone}
      className={`pp-person${dim && !selected ? ' is-dim' : ''}`}
      onClick={onPick}
      // Card makes a clickable card a button by itself. Here the name is that button.
      role={undefined}
      tabIndex={undefined}
    >
      <Avatar name={name} />
      <span className="pp-person-main">
        <button type="button" className="pp-person-name" aria-pressed={selected}>
          {name}
        </button>
        {sub ? <span className="pp-person-sub">{sub}</span> : null}
        {children}
      </span>
      {aside ? <span className="pp-person-aside">{aside}</span> : null}
    </Card>
  )
}

/** A responsive row of PersonCards. */
export function PersonRail({ children, label }: { children: ReactNode; label: string }) {
  return (
    <div className="pp-rail" role="group" aria-label={label}>
      {children}
    </div>
  )
}

/** A thin completion meter (data, not an accent: a full rounded track with a fill). */
export function Meter({ pct, tone = 'accent', label }: { pct: number; tone?: 'accent' | 'success'; label: string }) {
  const v = Math.max(0, Math.min(100, pct))
  return (
    <span
      className="pp-meter"
      data-tone={tone}
      role="meter"
      aria-label={label}
      aria-valuenow={Math.round(v)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span style={{ width: `${v}%` }} />
    </span>
  )
}
