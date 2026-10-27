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
        <h2 className="aim-card-title">Performance, last 7 days</h2>
        {summary === null || report.data === undefined ? null : (
          <span className="aim-meta">
            PR {formatPercent(summary.pr)} · lost {formatNumber(summary.lostKwh, 1)} kWh ·{' '}
            {report.data.tariff_lkr_per_kwh === null ? (
              <>
                LKR — <Link to="/settings#settings-economics">set tariff in Settings</Link>
              </>
            ) : (
              `LKR ${formatNumber(summary.lostLkr, 0)}`
            )}
            {report.data.dc_capacity_kwp === null ? (
              <>
                {' '}
                · <Link to="/settings#settings-economics">set DC capacity for PR</Link>
              </>
            ) : null}
          </span>
        )}
        <Link className="aim-panel-link" to="/reports">
          Reports
        </Link>
      </div>
      {report.error != null ? (
        <Text c="red" m={8}>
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
