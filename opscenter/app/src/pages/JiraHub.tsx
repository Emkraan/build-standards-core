// Jira hub: everything I track in Atlassian, one sidebar entry. Sprint is the
// landing tab (what is current and where my items stand), Needs me is sprint
// tickets the nightly close-out could not settle without my call, Backlog is my
// open work outside the sprint, Changes is JSM change requests waiting on my
// approval. Closed sprints (and the trend card under the Sprint tab) show only when the tracker has a sprint source.
// Tabs are routes (/work, /work/needs-me, /work/backlog,
// /work/changes, /work/closed, /work/closed/<sprint id>). Every ticket key links straight to Jira.
import { Navigate, useParams } from 'react-router-dom'
import Approvals from '../components/Approvals'
import { HubHeader } from '../components/HubHeader'
import SprintTrend from '../components/SprintTrend'
import { useApprovals, useBacklog, useClosedSprints, useJiraNeedsMe, useJiraSprint } from '../lib/data'
import Backlog from './Backlog'
import ClosedSprints from './ClosedSprints'
import NeedsMe from './NeedsMe'
import Sprint from './Sprint'
import './Jira.css'
import { CHANGES_NAME, pageTitle, TRACKER_NAME } from '../lib/config'

function Changes() {
  return (
    <div className="page">
      <p className="jr-lede">
        {CHANGES_NAME} change requests where I am the approver. Approve or decline in the portal, the rows link straight to it.
      </p>
      <Approvals />
    </div>
  )
}

export default function JiraHub() {
  const { tab } = useParams()
  const { data: sp } = useJiraSprint()
  const { data: bl } = useBacklog()
  const { data: ap } = useApprovals()
  const { data: nm } = useJiraNeedsMe()
  const { data: closed } = useClosedSprints()
  const closedOn = !!closed?.available && closed.sprints.length > 0
  const myOpen = sp ? sp.items.filter((i) => i.mine && i.status_category !== 'done').length : undefined
  // No sprint source: the closed sprints tab does not exist, and its route lands on the Sprint tab.
  if (tab === 'closed' && closed && !closedOn) return <Navigate to="/work" replace />
  const body =
    tab === 'closed' ? (
      <ClosedSprints />
    ) : tab === 'backlog' ? (
      <Backlog />
    ) : tab === 'changes' ? (
      <Changes />
    ) : tab === 'needs-me' ? (
      <NeedsMe />
    ) : (
      <>
        <Sprint />
        <div className="page">
          <SprintTrend />
        </div>
      </>
    )
  return (
    <div className="hub">
      <HubHeader
        title={pageTitle('/work', 'Work tracking')}
        subtitle={`My sprint, the tickets waiting on my call, my backlog and the changes waiting on my approval, ${
          nm?.read_only ? 'read only from data files on this host' : `live from ${TRACKER_NAME}`
        }.`}
        tabs={[
          { to: '/work', label: sp?.sprint ? `Sprint: ${sp.sprint.name}` : 'Sprint', n: myOpen, end: true },
          { to: '/work/needs-me', label: 'Needs me', n: nm?.count },
          { to: '/work/backlog', label: 'Backlog', n: bl?.count },
          { to: '/work/changes', label: 'Changes', n: ap?.pending.length },
          ...(closedOn ? [{ to: '/work/closed', label: 'Closed sprints' }] : []),
        ]}
      />
      <div className="hub-body">{body}</div>
    </div>
  )
}
