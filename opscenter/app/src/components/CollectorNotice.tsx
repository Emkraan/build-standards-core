// A signal source that missed its schedule, or an analysis that is too old, is a notice on every page and not only a row at the bottom
// of the Action Center. The server decides both (engine/board_build.py: `lapsed` per monitor row and `synth_stale`, written only when
// a schedule is configured), so a quiet weekend shows nothing and a host with no schedule sees no change.
import { Link } from 'react-router-dom'
import { collectorNotices } from '../lib/collectorNotices'
import type { AnalysisStamp, MonitorRow } from '../lib/collectorNotices'
import { useData } from '../lib/data'
import AlertBanner from './AlertBanner'

export default function CollectorNotice() {
  const { data: mon } = useData<{ monitors?: MonitorRow[] }>('monitors.json')
  const { data: board } = useData<AnalysisStamp>('action-center.json')
  return (
    <>
      {collectorNotices(mon?.monitors, board).map((n) => (
        <AlertBanner
          key={n.key}
          tone="warning"
          title={n.title}
          action={
            <Link className="btn" data-variant="secondary" data-size="sm" to="/platform/automation/jobs">
              Scheduled jobs
            </Link>
          }
        >
          {n.detail}
        </AlertBanner>
      ))}
    </>
  )
}
