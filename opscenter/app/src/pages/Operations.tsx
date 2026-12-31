// Operations: everything we run, in sections with one tab per item (/platform/<section>/<item>, DESIGN.md 12.46). One hub for
// builds, scheduled jobs, CI, backup, spend and the core: the Overview is one card per item, grouped under the same section
// titles, and every number on the Overview, the tabs and the rail comes from the server's problem list (GET /api/badges,
// `problems`). The client applies no threshold of its own. Old /builds, /infra/* and /core links redirect here (App.tsx).
import { EmptyState, HubHeader, HubOverview, hubPath, IconAlert, IconCheck, IconWarning, resolveHubRoute, Skeleton } from '@kit'
import type { AreaCardData, AreaTone } from '@kit'
import { lazy, Suspense } from 'react'
import type { ComponentType } from 'react'
import { Navigate, useLocation, useNavigate, useParams } from 'react-router-dom'
import HermesEngineCard from '../components/HermesEngineCard'
import HostRebootCard from '../components/HostRebootCard'
import PhoneAccess from '../components/PhoneAccess'
import StatusFilesView from '../components/StatusFilesView'
import LiveAutomation from '../components/LiveAutomation'
import { useBadges, useBuilds, useDarkLaunches } from '../lib/data'
import { splitLaunches } from '../lib/darkLaunches'
import { areaRows } from '../lib/platformAreas'
import type { ProblemItem, ProblemTone } from '../lib/data'
import CoreConsumption from './CoreConsumption'
import Ci from './infra/Ci'
import Github from './infra/Github'
import Jobs from './infra/Jobs'
import LiveJobs from './infra/LiveJobs'
import Spend from './infra/Spend'
import { StatRow } from '../components/StatRow'
import { navFor } from '../shell/nav'
import BuildTab from './operations/Builds'
import { renamedItem } from './operations/routes'
import { LIVE_AUTOMATION, OPERATIONS_BASE, operationsSections } from './operations/sections'
import type { OperationsSlot } from './operations/slots/types'
import './Infrastructure.css'
import { pageTitle } from '../lib/config'

// Every optional page is one file in operations/slots; none is named here, so adding one edits no shared list.
const SLOTS: OperationsSlot[] = Object.values(import.meta.glob<{ SLOT: OperationsSlot }>('./operations/slots/*.tsx', { eager: true }))
  .map((m) => m.SLOT)
  .sort((a, b) => a.key.localeCompare(b.key))

const PlatformAreas = lazy(() => import('../components/PlatformAreas'))
const ActiveBuilds = lazy(() => import('../components/ActiveBuilds'))

function CiAndGithub() {
  return (
    <div className="infra-stack">
      <LiveJobs />
      <Ci />
      <Github />
    </div>
  )
}

function RuntimeAndHost() {
  return (
    <div className="infra-stack">
      <HermesEngineCard />
      <HostRebootCard />
    </div>
  )
}

const BODY: Record<string, ComponentType> = {
  jobs: Jobs,
  ci: CiAndGithub,
  spend: Spend,
  core: CoreConsumption,
  'live-automation': LiveAutomation,
  hermes: RuntimeAndHost,
  devices: PhoneAccess,
  'status-files': StatusFilesView,
}

const TONE: Record<ProblemTone, AreaTone> = { needs_me: 'alert', worth_a_look: 'warn', healthy: 'good' }

function areaOf(i: ProblemItem, to: string): AreaCardData {
  return { key: i.item, label: i.label, to, tone: TONE[i.tone], live: i.running, headline: i.headline, detail: i.details }
}

export default function Operations() {
  const { section, item } = useParams()
  const { search, hash } = useLocation()
  const nav = useNavigate()
  const { data: badges } = useBadges()
  const { data: builds } = useBuilds()
  const { data: launches, error: launchesErr } = useDarkLaunches()
  // An optional page exists only when its slot answers (a 404 is off, the route is then absent). The list is fixed for the build,
  // so the hooks run in the same order on every render.
  // eslint-disable-next-line react-hooks/rules-of-hooks
  const states = SLOTS.map((slot) => ({ slot, ...slot.useState() }))
  const problems = badges?.problems
  // Live automation exists only when a dark launch registry has entries (a null provider hides the tab).
  const liveOn = !!launches && launches.launches.length > 0
  const sections = operationsSections(
    builds,
    problems,
    liveOn,
    states.filter((s) => s.on).map((s) => s.slot),
  )
  const moved = renamedItem(section, item, search, hash)
  const route = resolveHubRoute(OPERATIONS_BASE, sections, section, item)
  // The build items exist once the pipelines feed has loaded: wait for it before sending a deep link to the Overview.
  if (route.kind === 'redirect' && section === 'builds' && !builds) return <Skeleton />
  // The same wait for the Live automation deep link, until the registry has answered.
  if (route.kind === 'redirect' && item === LIVE_AUTOMATION.key && !launches && !launchesErr) return <Skeleton />
  // The same wait for an optional page's deep link, until its slot has answered.
  if (route.kind === 'redirect' && states.some((s) => s.slot.key === item && !s.settled)) return <Skeleton />
  if (moved) return <Navigate to={moved} replace />
  if (route.kind === 'redirect') return <Navigate to={`${route.to}${search}${hash}`} replace />
  const needs = problems?.counts.needs_me ?? 0
  const areas = (problems?.items ?? []).map((i) => areaOf(i, hubPath(OPERATIONS_BASE, sections, i.item)))
  // One card for Live automation, from the registry: what is acting right now. Acting automation is not a problem line.
  if (liveOn && launches) {
    const acting = splitLaunches(launches.launches).acting
    areas.push({
      key: LIVE_AUTOMATION.key,
      label: LIVE_AUTOMATION.label,
      to: hubPath(OPERATIONS_BASE, sections, LIVE_AUTOMATION.key),
      tone: 'good',
      headline: acting.length ? `${acting.length} acting on their own` : 'Nothing acting on its own',
      detail: acting.map((l) => l.title),
    })
  }
  const rollup = areaRows(problems)
  let body
  if (route.kind === 'overview') {
    body = (
      <div className="infra-stack">
        <StatRow
          label="Platform summary"
          stats={[
            { key: 'needs', label: 'Needs me', value: needs, sub: `in ${areas.filter((a) => a.tone === 'alert').length} areas`, icon: <IconAlert /> },
            { key: 'look', label: 'Worth a look', value: areas.filter((a) => a.tone === 'warn').length, icon: <IconWarning /> },
            { key: 'ok', label: 'Healthy', value: areas.filter((a) => a.tone === 'good').length, sub: `of ${areas.length} areas`, icon: <IconCheck /> },
          ]}
        />
        <Suspense fallback={null}>
          <ActiveBuilds />
        </Suspense>
        {rollup && rollup.length > 0 && (
          <Suspense fallback={null}>
            <PlatformAreas rows={rollup} />
          </Suspense>
        )}
        {problems && areas.length === 0 ? (
          <EmptyState compact pose="idle" title="Nothing is configured to run here yet." />
        ) : (
          <HubOverview
            sections={sections}
            areas={areas}
            summary={
              problems
                ? needs
                  ? `${needs} area${needs === 1 ? '' : 's'} need${needs === 1 ? 's' : ''} me. The counts are the same list as the Operations badge in the rail.`
                  : 'Nothing needs me. The counts are the same list as the Operations badge in the rail.'
                : 'Checking every area.'
            }
          />
        )}
      </div>
    )
  } else if (route.section.key === 'builds') {
    body = <BuildTab product={route.item.key} />
  } else {
    const Body = BODY[route.item.key] ?? SLOTS.find((s) => s.key === route.item.key)?.Body
    body = Body ? <Body /> : null
  }
  return (
    <div className="hub infra operations">
      <HubHeader
        title={pageTitle('/platform', 'Platform')}
        icon={navFor('/platform')?.icon}
        subtitle="The releases, jobs, host and standards that keep our platform running."
        base={OPERATIONS_BASE}
        sections={sections}
        section={section}
        item={item}
        onNavigate={(path) => nav(path)}
      />
      <div className="hub-body">{body}</div>
    </div>
  )
}
