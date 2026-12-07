import { Text } from '@mantine/core'
import { Link } from 'react-router'
import { TableSkeleton } from '../../components/Skeletons.tsx'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { addDaysIso, formatNumber, formatPercent, plantTodayIso, summarise } from './performance.ts'
import { usePerformance } from './queries.ts'
import { DailyTable } from './ReportsPage.tsx'

/** Overview section: the last seven plant-local days, today included. */
export function PerformanceCard({ plantId, timeZone }: { readonly plantId: string | null; readonly timeZone: string }) {
  const today = plantTodayIso(new Date(), timeZone)
  const from = addDaysIso(today, -6)
  const to = addDaysIso(today, 1)
  const report = usePerformance(plantId, from, to)
  const summary = report.data === undefined ? null : summarise(report.data)
  return (
    <section className="aim-card aim-panel-flush" aria-label="Performance">
      <div className="aim-panel-head">
        <div>
          <h2 className="aim-card-title">Performance, last 7 days</h2>
          <p className="aim-card-note" style={{ margin: '2px 0 0' }}>
            Daily plant yield, Performance Ratio (PR), and estimated losses from low-performing strings.
          </p>
        </div>
        <Link className="aim-panel-link" to="/reports">
          Reports
        </Link>
      </div>
      {summary === null || report.data === undefined ? null : (
        <div className="aim-perf-summary">
          <div className="aim-perf-stat">
            <span className="aim-perf-stat-label">7-day PR</span>
            <strong className="aim-perf-stat-value">{formatPercent(summary.pr)}</strong>
            {report.data.dc_capacity_kwp === null ? (
              <span className="aim-perf-stat-hint">
                <Link to="/settings#settings-economics">set DC capacity for PR</Link>
              </span>
            ) : null}
          </div>
          <div className="aim-perf-stat">
            <span className="aim-perf-stat-label">Energy lost (low strings)</span>
            <strong className="aim-perf-stat-value">{formatNumber(summary.lostKwh, 1)} kWh</strong>
          </div>
          <div className="aim-perf-stat">
            <span className="aim-perf-stat-label">Estimated loss value</span>
            <strong className="aim-perf-stat-value">
              {report.data.tariff_lkr_per_kwh === null ? 'LKR —' : `LKR ${formatNumber(summary.lostLkr, 0)}`}
            </strong>
            {report.data.tariff_lkr_per_kwh === null ? (
              <span className="aim-perf-stat-hint">
                <Link to="/settings#settings-economics">set tariff in Settings</Link>
              </span>
            ) : null}
          </div>
        </div>
      )}
      {report.error != null ? (
        <Text c="red" m={12}>
          {apiErrorMessage(report.error, 'Could not load performance')}
        </Text>
      ) : report.data === undefined ? (
        report.isPending && plantId !== null ? <TableSkeleton label="Loading performance" columns={6} /> : null
      ) : (
        <DailyTable days={report.data.days} compact />
      )}
    </section>
  )
}
