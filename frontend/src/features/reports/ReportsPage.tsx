import { Button, Stack, Table, Text, TextInput } from '@mantine/core'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { PageTitle } from '../../components/PageTitle.tsx'
import { TableSkeleton } from '../../components/Skeletons.tsx'
import { apiErrorMessage, showApiError } from '../../lib/apiError.ts'
import {
  addDaysIso,
  formatNumber,
  formatPercent,
  isIsoDay,
  lossNoteText,
  plantTodayIso,
  prNoteText,
  stringTotals,
  summarise,
  weekStartIso,
  type DayPerformance,
  type PerformanceReport,
} from './performance.ts'
import { downloadPerformance, usePerformance } from './queries.ts'

export function ReportsPage() {
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const today = plantTodayIso(new Date(), timeZone)
  const [params, setParams] = useSearchParams()
  const requested = params.get('week')
  const week = weekStartIso(requested !== null && isIsoDay(requested) ? requested : today)
  const from = week
  const weekEnd = addDaysIso(week, 7)
  const to = weekEnd < addDaysIso(today, 1) ? weekEnd : addDaysIso(today, 1)
  const report = usePerformance(plantId, from, to)
  const [downloading, setDownloading] = useState<'csv' | 'pdf' | null>(null)
  const thisWeek = weekStartIso(today)

  function goTo(day: string): void {
    const next = new URLSearchParams(params)
    next.set('week', weekStartIso(day))
    setParams(next, { replace: true })
  }

  async function download(format: 'csv' | 'pdf'): Promise<void> {
    if (plantId === null) {
      return
    }
    setDownloading(format)
    try {
      await downloadPerformance(plantId, from, to, format)
    } catch (error) {
      showApiError(error, `Could not download the ${format.toUpperCase()}`)
    } finally {
      setDownloading(null)
    }
  }

  return (
    <Stack className="aim-page-stack" gap={16}>
      <PageTitle>Reports</PageTitle>
      <section className="aim-card aim-page-controls" aria-label="Report controls">
        <div className="aim-toolbar" role="toolbar" aria-label="Report week">
          <Button size="xs" variant="default" onClick={() => goTo(addDaysIso(week, -7))}>
            Previous week
          </Button>
          <TextInput
            type="date"
            size="xs"
            label="Week starting"
            value={week}
            max={today}
            onChange={(event) => {
              const value = event.currentTarget.value
              if (isIsoDay(value)) {
                goTo(value)
              }
            }}
          />
          <Button size="xs" variant="default" onClick={() => goTo(addDaysIso(week, 7))} disabled={week >= thisWeek}>
            Next week
          </Button>
          <Button size="xs" variant="subtle" onClick={() => goTo(today)} disabled={week === thisWeek}>
            This week
          </Button>
          <span className="aim-env-chip" style={{ alignSelf: 'flex-end' }}>
            {from} to {addDaysIso(to, -1)} · plant time
          </span>
          <div className="aim-toolbar-end" style={{ display: 'flex', gap: 8 }}>
            <Button size="xs" variant="default" loading={downloading === 'csv'} disabled={plantId === null} onClick={() => void download('csv')}>
              Download CSV
            </Button>
            <Button size="xs" variant="default" loading={downloading === 'pdf'} disabled={plantId === null} onClick={() => void download('pdf')}>
              Download PDF
            </Button>
          </div>
        </div>
      </section>
      {report.error != null ? (
        <Text c="red">{apiErrorMessage(report.error, 'Could not load the performance report')}</Text>
      ) : null}
      {report.data === undefined ? (
        report.isPending && plantId !== null ? <TableSkeleton label="Loading performance" columns={8} /> : null
      ) : (
        <ReportBody report={report.data} />
      )}
    </Stack>
  )
}

export function SettingsHints({ report }: { readonly report: PerformanceReport }) {
  return (
    <>
      {report.dc_capacity_kwp === null ? (
        <p className="aim-notice" role="note">
          PR shows — until the plant DC capacity is set: <Link to="/settings#settings-economics">set capacity in Settings</Link>
        </p>
      ) : null}
      {report.tariff_lkr_per_kwh === null ? (
        <p className="aim-notice" role="note">
          LKR shows — until a tariff is set: <Link to="/settings#settings-economics">set tariff in Settings</Link>
        </p>
      ) : null}
    </>
  )
}

function ReportBody({ report }: { readonly report: PerformanceReport }) {
  const summary = summarise(report)
  const totals = stringTotals(report)
  return (
    <>
      <SettingsHints report={report} />
      <div className="aim-kpis aim-kpis-4" aria-label="Week figures">
        <div className="aim-kpi">
          <p className="aim-kpi-label">Yield</p>
          <p className="aim-kpi-value">{formatNumber(summary.yieldKwh, 0)}</p>
          <p className="aim-kpi-sub">kWh, sum of daily yields</p>
        </div>
        <div className="aim-kpi">
          <p className="aim-kpi-label">Insolation</p>
          <p className="aim-kpi-value">{formatNumber(summary.insolation, 2)}</p>
          <p className="aim-kpi-sub">kWh/m², plant irradiance sensor</p>
        </div>
        <div className="aim-kpi">
          <p className="aim-kpi-label">Performance ratio</p>
          <p className="aim-kpi-value">{formatPercent(summary.pr)}</p>
          <p className="aim-kpi-sub">
            {report.dc_capacity_kwp === null ? 'DC capacity not set' : `Energy-weighted · ${formatNumber(report.dc_capacity_kwp, 0)} kWp`}
          </p>
        </div>
        <div className="aim-kpi">
          <p className="aim-kpi-label">Energy lost, low strings</p>
          <p className="aim-kpi-value">{formatNumber(summary.lostKwh, 1)}</p>
          <p className="aim-kpi-sub">
            kWh · {summary.lostLkr === null ? 'LKR —' : `LKR ${formatNumber(summary.lostLkr, 0)}`}
          </p>
        </div>
      </div>
      <section className="aim-card aim-panel-flush" aria-label="Daily performance">
        <div className="aim-panel-head">
          <h2 className="aim-card-title">Daily performance</h2>
          <span className="aim-meta">Low = actual ÷ expected below {report.low_current_ratio.toFixed(2)}</span>
        </div>
        <DailyTable days={report.days} />
      </section>
      <section className="aim-card aim-panel-flush" aria-label="Strings with lost energy">
        <div className="aim-panel-head">
          <h2 className="aim-card-title">Strings with lost energy</h2>
          <span className="aim-meta">Week total, faulty or low strings</span>
        </div>
        {totals.length === 0 ? (
          <Text m={8} size="sm">
            No string lost energy in this period, or the expected value could not be computed.
          </Text>
        ) : (
          <div className="aim-table-wrap">
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Inverter</Table.Th>
                  <Table.Th>String</Table.Th>
                  <Table.Th className="aim-num">Lost kWh</Table.Th>
                  <Table.Th className="aim-num">Lost LKR</Table.Th>
                  <Table.Th className="aim-num">Low time</Table.Th>
                  <Table.Th className="aim-num">Days</Table.Th>
                  <Table.Th className="aim-num">Worst ratio</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {totals.map((total) => (
                  <Table.Tr key={total.stringId}>
                    <Table.Td>{total.inverterCode}</Table.Td>
                    <Table.Td>
                      <Link to={`/strings/${total.stringId}`}>{total.stringCode}</Link>
                    </Table.Td>
                    <Table.Td className="aim-num">{formatNumber(total.lostKwh, 2)}</Table.Td>
                    <Table.Td className="aim-num">{formatNumber(total.lostLkr, 0)}</Table.Td>
                    <Table.Td className="aim-num">{formatNumber(total.lowMinutes / 60, 1)} h</Table.Td>
                    <Table.Td className="aim-num">{total.days}</Table.Td>
                    <Table.Td className="aim-num">{formatNumber(total.worstRatio, 2)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </div>
        )}
      </section>
      <section className="aim-card" aria-label="How these figures are computed">
        <h2 className="aim-card-title">How these figures are computed</h2>
        <ul className="aim-meta" style={{ margin: '4px 0 0', paddingLeft: 18 }}>
          <li>PR = E ÷ (P<sub>DC</sub> × H). E is the day's yield (kWh), P<sub>DC</sub> the DC capacity (kWp), H the irradiation (kWh/m²) integrated from the plant irradiance sensor (gaps over 30 min are not bridged).</li>
          <li>Energy lost = Σ (expected − actual current) × string voltage × interval, over readings where actual ÷ expected is below the low ratio and irradiance is at least the evaluation minimum. Expected current comes from the baseline. Intervals are capped at 15 min.</li>
          <li>LKR = kWh lost × tariff. Nothing is estimated: a figure is — when an input is missing, with the reason.</li>
        </ul>
      </section>
    </>
  )
}

export function dayNote(day: DayPerformance): string {
  const notes: string[] = []
  if (day.pr_note !== null && day.pr_note !== undefined) {
    notes.push(prNoteText[day.pr_note])
  }
  if (day.loss_note !== null && day.loss_note !== undefined) {
    notes.push(lossNoteText[day.loss_note])
  }
  return notes.join(' · ')
}

export function DailyTable({ days, compact = false }: { readonly days: readonly DayPerformance[]; readonly compact?: boolean }) {
  return (
    <div className="aim-table-wrap">
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Date</Table.Th>
            <Table.Th className="aim-num">Yield kWh</Table.Th>
            {compact ? null : <Table.Th className="aim-num">H kWh/m²</Table.Th>}
            <Table.Th className="aim-num">PR</Table.Th>
            {compact ? null : <Table.Th className="aim-num">Expected kWh</Table.Th>}
            <Table.Th className="aim-num">Lost kWh</Table.Th>
            <Table.Th className="aim-num">Lost LKR</Table.Th>
            <Table.Th className="aim-num">Low strings</Table.Th>
            {compact ? null : <Table.Th>Note</Table.Th>}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {days.map((day) => (
            <Table.Tr key={day.date}>
              <Table.Td className="aim-time">{day.date}</Table.Td>
              <Table.Td className="aim-num">{formatNumber(day.yield_kwh, 1)}</Table.Td>
              {compact ? null : <Table.Td className="aim-num">{formatNumber(day.insolation_kwh_m2, 2)}</Table.Td>}
              <Table.Td className="aim-num" title={day.pr_note === null ? undefined : prNoteText[day.pr_note]}>
                {formatPercent(day.pr)}
              </Table.Td>
              {compact ? null : <Table.Td className="aim-num">{formatNumber(day.expected_kwh, 1)}</Table.Td>}
              <Table.Td className="aim-num" title={day.loss_note === null ? undefined : lossNoteText[day.loss_note]}>
                {formatNumber(day.lost_kwh, 2)}
              </Table.Td>
              <Table.Td className="aim-num">{formatNumber(day.lost_lkr, 0)}</Table.Td>
              <Table.Td className="aim-num">{day.lost_kwh === null ? '—' : day.strings.length}</Table.Td>
              {compact ? null : <Table.Td className="aim-cell-clip aim-meta">{dayNote(day)}</Table.Td>}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </div>
  )
}
