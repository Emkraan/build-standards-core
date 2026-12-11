// Team hub: the current assessment cycle, each member's review record, the
// annual review I write once a year, and the month-over-month trend. One
// sidebar entry; tabs are routes (/team, /team/members, /team/yearly,
// /team/history).
import { useNavigate, useParams } from 'react-router-dom'
import { PageHeader } from '../components/ds/PageHeader'
import { useYearlyReviews } from '../lib/data'
import MemberReviews from './MemberReviews'
import TeamHistory from './TeamHistory'
import TeamPerformance from './TeamPerformance'
import YearlyReview from './YearlyReview'
import './Team.css'

export default function TeamHub() {
  const { tab } = useParams()
  const navigate = useNavigate()
  const { data: yr } = useYearlyReviews()
  const year = String(new Date().getFullYear())
  const recs = yr?.reviews?.[year] || {}
  const roster = yr?.people || []
  const notFinal = roster.filter((n) => recs[n]?.status !== 'final').length
  const body =
    tab === 'history' ? <TeamHistory /> : tab === 'members' ? <MemberReviews /> : tab === 'yearly' ? <YearlyReview /> : <TeamPerformance />
  return (
    <div className="hub">
      <PageHeader
        subtitle="How the team did this cycle, each member's review, the yearly review and the trends."
        base="/team"
        indexKey=""
        tabs={[
          { key: '', label: 'This cycle' },
          { key: 'members', label: 'Member reviews' },
          { key: 'yearly', label: `Yearly review ${year}`, count: yr ? notFinal : undefined },
          { key: 'history', label: 'Trends' },
        ]}
        item={tab ?? ''}
        onNavigate={(path) => navigate(path)}
      />
      <div className="hub-body">{body}</div>
    </div>
  )
}
