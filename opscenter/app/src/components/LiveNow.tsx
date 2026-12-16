// The work feed of the Live tab (GET api/now): every moving piece in one place. One Segmented picks the state of the work (Needs me, Running,
// Waiting, Stuck, Just finished) and a Lane filter narrows it, so there is no third tab row. Each row says in plain words what it is, why it sits
// in that state and what happens next, and links to the real source and to the page that holds the detail. The state and lane live in the address
// (?state=running&lane=build), so a filtered view can be shared. It reads and links only. The decisions live in lib/nowFeed.ts.
import type { DotTone, StatusTone } from '@kit'
import { Skeleton } from '@kit'
import { Link, useSearchParams } from 'react-router-dom'
import { EmptyState } from './ds/EmptyState'
import { FilterMenu } from './ds/FilterMenu'
import { Panel, Row } from './ds/Panel'
import { Section } from './ds/Section'
import { Segmented } from './ds/Segmented'
import { StatusPill } from './ds/StatusPill'
import { LoadError } from './StateBlocks'
import type { NowItem, NowState } from '../lib/nowFeed'
import { appPath, nowGroups, nowRows, openState } from '../lib/nowFeed'
import { useNow, useNowFeed } from '../lib/data'
import { relAgo } from '../lib/time'
import './LiveNow.css'

const TONE: Record<NowState, DotTone & StatusTone> = { needs_you: 'warning', running: 'info', waiting: 'neutral', stuck: 'danger', finished: 'success' }
const WORD: Record<NowState, string> = { needs_you: 'needs me', running: 'running', waiting: 'waiting', stuck: 'stuck', finished: 'done' }
const BLURB: Record<NowState, string> = {
  needs_you: 'Waiting on a decision or a click from me.',
  running: 'Working right now. Nothing for me to do.',
  waiting: 'Parked until something outside moves, such as a merge check or a gate.',
  stuck: 'Broken or far overdue. Nothing moves it on its own.',
  finished: 'Done in the last day. It leaves this list by itself.',
}

function LiveRow({ item, now }: { item: NowItem; now: number }) {
  const app = appPath(item.app)
  return (
    <Row
      dot={TONE[item.state]}
      title={item.title}
      right={
        <>
          <StatusPill status={WORD[item.state]} />
          <span className="now-row-age">{item.since ? relAgo(item.since, now) : ''}</span>
        </>
      }
      detail={
        <>
          {item.what && <span>{item.what}</span>}
          {item.next && (
            <span>
              <strong>Next:</strong> {item.next}
            </span>
          )}
          {(item.links.length > 0 || app) && (
            <span className="now-row-links">
              {item.links.map((l) => (
                <a key={l.url} className="now-link" href={l.url} target="_blank" rel="noreferrer noopener">
                  {l.label}
                </a>
              ))}
              {app && (
                <Link className="now-link" to={app}>
                  Open
                </Link>
              )}
            </span>
          )}
        </>
      }
    />
  )
}

export default function LiveNow() {
  const { data: feed, error } = useNowFeed()
  const now = useNow(30_000)
  const [params, setParams] = useSearchParams()
  if (error && !feed) return <LoadError title="The work feed did not load" error={error} />
  if (!feed) return <Skeleton variant="lines" count={6} label="Loading the work feed" />
  if (!feed.configured) return null
  const state = openState(feed, params.get('state'))
  const lane = feed.lanes.some((l) => l.key === params.get('lane')) ? (params.get('lane') as string) : ''
  const put = (key: string, value: string, fallback: string) =>
    setParams(
      (p) => {
        const n = new URLSearchParams(p)
        if (value === fallback) n.delete(key)
        else n.set(key, value)
        return n
      },
      { replace: true },
    )
  const countIn = (s: NowState) => nowRows(feed, s, lane).length
  const groups = nowGroups(feed, state, lane)
  const label = feed.states.find((s) => s.key === state)?.label.toLowerCase() ?? state
  return (
    <div className="now-page">
      <div className="now-bar">
        <Segmented
          label="Work by state"
          value={state}
          onChange={(s) => put('state', s, 'needs_you')}
          options={feed.states.map((s) => ({ value: s.key, label: s.label, count: countIn(s.key), tone: s.key === 'stuck' && countIn(s.key) > 0 ? 'danger' : undefined }))}
        />
        {feed.lanes.length > 1 && (
          <FilterMenu
            label="Lane"
            value={lane || 'all'}
            allValue="all"
            onChange={(l) => put('lane', l, 'all')}
            tip="Narrow the list to one lane"
            options={[
              { value: 'all', label: 'All lanes', count: nowRows(feed, state, '').length },
              ...feed.lanes.map((l) => ({ value: l.key, label: l.label, count: nowRows(feed, state, l.key).length })),
            ]}
          />
        )}
      </div>
      <p className="now-blurb">{BLURB[state]}</p>
      {feed.errors.length > 0 && (
        <p className="now-blurb">
          Not all sources answered ({feed.errors.map((e) => e.source).join(', ')}). What is listed is still correct, it may be missing rows.
        </p>
      )}
      {groups.length === 0 ? (
        <Panel>
          <EmptyState title="Nothing here." body={`No ${label} work${lane ? ` in ${feed.lanes.find((l) => l.key === lane)?.label ?? lane}` : ''}.`} />
        </Panel>
      ) : (
        groups.map((g) => (
          <Section key={g.lane.key} title={g.lane.label} count={g.items.length}>
            <Panel flush>
              {g.items.map((i) => (
                <LiveRow key={i.id} item={i} now={now} />
              ))}
            </Panel>
          </Section>
        ))
      )}
    </div>
  )
}
