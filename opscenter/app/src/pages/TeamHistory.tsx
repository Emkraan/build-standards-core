import type { TableColumn } from '@kit'
import { Badge, Button, Skeleton, Table, Toolbar } from '@kit'
import { useMemo, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { FilterConfig } from '../components/FilterBar'
import { FilterBar, useTableFilters } from '../components/FilterBar'
import type { HistoryMaster } from '../lib/data'
import { useData } from '../lib/data'
import { activeCount } from '../lib/tableFilters'
import { EmptyState } from '../components/ds/EmptyState'
import { Panel } from '../components/ds/Panel'
import { Section } from '../components/ds/Section'
import type { SegOption } from '../components/ds/Segmented'
import { Segmented } from '../components/ds/Segmented'
import { ChartLegend, ChartTip, usePeopleChart } from './people/chart'
import './Team.css'

const SERIES: SegOption<string>[] = [
  { value: 'completion_pct', label: 'Completion %' },
  { value: 'points_delivered', label: 'Points delivered' },
  { value: 'done', label: 'Tickets done' },
  { value: 'carryover', label: 'Carryover' },
  { value: 'mid_cycle_intake', label: 'Mid-cycle intake' },
]

interface LedgerRow {
  id: string
  period: string
  month: string
  sprints: string
  name: string
  completion: number
  delivered: number
  committed: number
  done: number
  assigned: number
  carryover: number
  intake: number
}

const LEDGER_COLS: TableColumn<LedgerRow>[] = [
  {
    key: 'period',
    header: 'Period', width: '152px',
    render: (r) => (
      <span className="th-period">
        <b>{r.period}</b>
        <small>{r.month}</small>
      </span>
    ),
  },
  { key: 'sprints', header: 'Sprints', width: '208px' },
  { key: 'name', header: 'Engineer', width: '201px' },
  {
    key: 'completion',
    header: 'Completion', width: '153px',
    numeric: true,
    render: (r) => (
      <Badge tone={r.completion >= 90 ? 'success' : r.completion >= 75 ? 'warning' : 'danger'} dot>
        {r.completion}%
      </Badge>
    ),
  },
  { key: 'delivered', header: 'Pts deliv.', width: '133px', numeric: true, render: (r) => `${r.delivered}/${r.committed}` },
  { key: 'done', header: 'Done', width: '101px', numeric: true, render: (r) => `${r.done}/${r.assigned}` },
  { key: 'carryover', header: 'Carry', width: '103px', numeric: true },
  { key: 'intake', header: 'Intake', width: '110px', numeric: true },
]

// The ledger holds a row per engineer per run, so it grows each cycle. The filter bar narrows it and the newest
// rows show until the reader opens the rest.
const LEDGER_FILTERS: FilterConfig<LedgerRow> = {
  facets: [
    { key: 'engineer', label: 'Engineer', values: (r) => [r.name] },
    { key: 'sprint', label: 'Sprint', values: (r) => r.sprints.split(', ') },
  ],
  chips: [
    { key: 'low', label: 'Completion below 75%', test: (r) => r.completion < 75 },
    { key: 'carry', label: 'Carryover over 5', test: (r) => r.carryover > 5 },
  ],
  textOf: (r) => `${r.name} ${r.sprints} ${r.period}`,
  noun: 'rows',
  placeholder: 'Search engineer, sprint or date',
}
const LATEST_ROWS = 20

export default function TeamHistory() {
  const { data, error } = useData<HistoryMaster>('history-master.json')
  const [metric, setMetric] = useState('completion_pct')
  const [year, setYear] = useState<string>('all')
  const [showAll, setShowAll] = useState(false)
  const chart = usePeopleChart()

  const { runs, years, engineers, chartData } = useMemo(() => {
    if (!data) return { runs: [], years: [], engineers: [], chartData: [] }
    let runs = [...data.runs].sort((a, b) => (a.period_end || '').localeCompare(b.period_end || ''))
    const years = Array.from(new Set(runs.map((r) => r.year))).sort()
    if (year !== 'all') runs = runs.filter((r) => r.year === year)
    const engineers = Array.from(new Set(runs.flatMap((r) => r.engineers.map((e) => e.name)))).sort()
    // One point per sprint. The two earlier four-week reads overlap their sprints,
    // so the chart skips them (the ledger below still lists them).
    const perSprint = runs.filter((r) => (r.sprint_ids || []).length === 1)
    const chartData = (perSprint.length ? perSprint : runs).map((r) => {
      const row: Record<string, string | number> = { label: r.sprints.join('+'), period: r.period_end }
      r.engineers.forEach((e) => {
        row[e.name] = (e as unknown as Record<string, number>)[metric]
      })
      return row
    })
    return { runs, years, engineers, chartData }
  }, [data, metric, year])

  const ledger = useMemo<LedgerRow[]>(
    () =>
      runs
        .flatMap((r) =>
          r.engineers.map((e) => ({
          id: `${r.run_key}-${e.name}`,
          period: r.period_end,
          month: r.month,
          sprints: r.sprints.join(', '),
          name: e.name,
          completion: e.completion_pct,
          delivered: e.points_delivered,
          committed: e.points_committed,
          done: e.done,
          assigned: e.assigned,
          carryover: e.carryover,
          intake: e.mid_cycle_intake,
        })),
        )
        .sort((a, b) => b.period.localeCompare(a.period)),
    [runs],
  )

  const tf = useTableFilters(ledger, LEDGER_FILTERS)

  if (error) return <EmptyState title="Could not load review history." />
  if (!data) return <Skeleton variant="card" count={2} label="Loading review history" />

  const single = runs.length < 2
  const filtering = activeCount(tf.state) > 0
  const capped = !showAll && !filtering && tf.filtered.length > LATEST_ROWS
  const shown = capped ? tf.filtered.slice(0, LATEST_ROWS) : tf.filtered
  const label = SERIES.find((s) => s.value === metric)?.label
  const color = (i: number) => chart.t.series[i % chart.t.series.length]

  return (
    <div className="th pp-table">
      <p className="pp-lede">
        {data.run_count} assessment run(s) on file, month over month and year over year.
      </p>

      <Toolbar label="Trend filters">
        <Segmented label="Metric" options={SERIES} value={metric} onChange={setMetric} />
        <Segmented
          label="Year"
          options={[{ value: 'all', label: 'All' }, ...years.map((y) => ({ value: y, label: y }))]}
          value={year}
          onChange={setYear}
        />
      </Toolbar>

      <Section
        title={`Trend: ${label}`}
        description={
          single ? 'One run recorded so far. The trend line fills in as each sprint closes.' : `${runs.length} runs, one line per engineer`
        }
      >
        <Panel>
        <ResponsiveContainer width="100%" height={320}>
          <LineChart data={chartData} margin={{ top: 12, right: 20, left: -10, bottom: 0 }}>
            <CartesianGrid stroke={chart.t.grid} strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="label" tick={chart.axisTick} axisLine={{ stroke: chart.t.grid }} tickLine={false} />
            <YAxis tick={chart.axisTick} axisLine={false} tickLine={false} />
            <Tooltip content={<ChartTip />} cursor={{ stroke: chart.t.grid }} />
            {engineers.map((e, i) => (
              <Line key={e} type="monotone" dataKey={e} stroke={color(i)} strokeWidth={2.5} dot={{ r: 4, fill: color(i) }} connectNulls />
            ))}
          </LineChart>
        </ResponsiveContainer>
        <ChartLegend items={engineers.map((e, i) => ({ label: e, color: color(i) }))} />
        </Panel>
      </Section>

      <Section
        title="Every assessment run"
        description="One row per engineer per run, newest first"
      >
        <Panel flush>
        <FilterBar tf={tf} />
        <Table
          caption="Run ledger"
          columns={LEDGER_COLS}
          rows={shown}
          rowKey={(r) => r.id}
          defaultSort={{ key: 'period', dir: 'desc' }}
          empty={<EmptyState title="No runs recorded for this year" />}
          noMatch={<EmptyState title="No matching runs" body="Try a shorter or different filter." />}
          mobile="cards"
        />
        {(capped || (showAll && !filtering && ledger.length > LATEST_ROWS)) && (
          <Button size="sm" variant="ghost" className="th-more" onClick={() => setShowAll((v) => !v)}>
            {showAll ? `Show the latest ${LATEST_ROWS} rows` : `Show all ${tf.filtered.length} rows`}
          </Button>
        )}
        </Panel>
      </Section>
    </div>
  )
}
