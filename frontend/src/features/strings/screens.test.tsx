import { MantineProvider } from '@mantine/core'
import { fireEvent, render, screen } from '@testing-library/react'
import { type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { theme } from '../../app/theme.ts'
import chartFixture from './fixtures/chart.json' with { type: 'json' }
import { chartRange, chartRangeEndsAtNow } from './chartData.ts'
import { HeatmapGrid, HeatmapLegend } from './HeatmapGrid.tsx'
import {
  HIGH_COLOUR,
  LOW_COLOUR,
  NORMAL_COLOUR,
  NO_BASELINE_COLOUR,
  UNMONITORED_COLOUR,
  formatTally,
  heatmapTally,
  snapshotNotice,
  type HeatmapAlertModel,
  type HeatmapFlagModel,
  type HeatmapStringModel,
} from './heatmap.ts'
import { StringChart } from './StringChart.tsx'

function renderHeatmap({
  strings,
  flags = [],
  alerts = [],
  lowRatio = 0.6,
  highRatio = 1.4,
}: {
  strings: HeatmapStringModel[]
  flags?: HeatmapFlagModel[]
  alerts?: HeatmapAlertModel[]
  lowRatio?: number
  highRatio?: number
}) {
  return render(
    <MantineProvider theme={theme}>
      <MemoryRouter>
        <HeatmapGrid
          groups={[{ id: 'inv-1', name: 'Inverter 1', code: 'INV-1', strings }]}
          flags={flags}
          alerts={alerts}
          lowRatio={lowRatio}
          highRatio={highRatio}
        />
      </MemoryRouter>
    </MantineProvider>,
  )
}

function renderChart(ui: ReactNode) {
  return render(<MantineProvider theme={theme}>{ui}</MantineProvider>)
}

describe('heatmap and string chart', () => {
  it('colours a ratio of 0.5 as low when the low threshold is 0.60', () => {
    renderHeatmap({
      strings: [
        { id: 's-low', code: 'PV-LOW', monitored: true, deviationRatio: 0.5 },
        { id: 's-deep', code: 'PV-DEEP', monitored: true, deviationRatio: 0.1 },
      ],
      lowRatio: 0.6,
      highRatio: 1.4,
    })

    const low = screen.getByRole('link', { name: 'PV-LOW, Low' })
    const deeper = screen.getByRole('link', { name: 'PV-DEEP, Low' })
    expect(low).toHaveAttribute('data-tone', 'low')
    expect(low).toHaveAttribute('data-colour', LOW_COLOUR)
    expect(deeper).toHaveAttribute('data-tone', 'low')
  })

  it('keeps a ratio of 0.5 inside the band when the low threshold is 0.40', () => {
    renderHeatmap({
      strings: [{ id: 's-mid', code: 'PV-MID', monitored: true, deviationRatio: 0.5 }],
      lowRatio: 0.4,
      highRatio: 1.4,
    })

    expect(screen.getByRole('link', { name: 'PV-MID, In range' })).toHaveAttribute('data-tone', 'normal')
  })

  it('colours the threshold edges and the high band', () => {
    renderHeatmap({
      strings: [
        { id: 's-low-edge', code: 'PV-LOW-EDGE', monitored: true, deviationRatio: 0.6 },
        { id: 's-high-edge', code: 'PV-HIGH-EDGE', monitored: true, deviationRatio: 1.4 },
        { id: 's-high', code: 'PV-HIGH', monitored: true, deviationRatio: 1.5 },
      ],
      lowRatio: 0.6,
      highRatio: 1.4,
    })

    expect(screen.getByRole('link', { name: 'PV-LOW-EDGE, In range' })).toHaveAttribute(
      'data-colour',
      NORMAL_COLOUR,
    )
    expect(screen.getByRole('link', { name: 'PV-HIGH-EDGE, In range' })).toHaveAttribute(
      'data-colour',
      NORMAL_COLOUR,
    )
    const high = screen.getByRole('link', { name: 'PV-HIGH, High' })
    expect(high).toHaveAttribute('data-tone', 'high')
    expect(high).toHaveAttribute('data-colour', HIGH_COLOUR)
  })

  it('names a null ratio on a monitored string No baseline', () => {
    renderHeatmap({
      strings: [{ id: 's-none', code: 'PV-NONE', monitored: true, deviationRatio: null }],
    })

    const cell = screen.getByRole('link', { name: 'PV-NONE, No baseline' })
    expect(cell).toHaveAttribute('title', 'PV-NONE · No baseline')
    expect(cell).toHaveAttribute('data-tone', 'no-baseline')
    expect(cell).toHaveAttribute('data-colour', NO_BASELINE_COLOUR)
    expect(cell.getAttribute('data-colour')).not.toBe(UNMONITORED_COLOUR)
  })

  it('keeps an unmonitored string grey and hides flag and alert badges', () => {
    renderHeatmap({
      strings: [{ id: 's-off', code: 'PV-OFF', monitored: false, deviationRatio: 0.2 }],
      flags: [{ stringId: 's-off', fingerprint: 'low_current' }],
      alerts: [
        {
          id: 'alert-off',
          stringId: 's-off',
          status: 'open',
          severity: 'high',
          recoveredAt: null,
        },
      ],
    })

    const cell = screen.getByRole('link', { name: 'PV-OFF, Not monitored' })
    expect(cell).toHaveAttribute('data-tone', 'unmonitored')
    expect(cell).toHaveAttribute('data-colour', UNMONITORED_COLOUR)
    expect(cell).toHaveAttribute('href', '/strings/s-off')
    expect(cell).not.toHaveAttribute('data-flags')
    expect(cell).not.toHaveAttribute('data-alerts')
    expect(cell.querySelector('.aim-cell-alarm')).toBeNull()
  })

  it('shows a flag badge and an alert badge on the same string', () => {
    renderHeatmap({
      strings: [{ id: 's-both', code: 'PV-BOTH', monitored: true, deviationRatio: 1 }],
      flags: [{ stringId: 's-both', fingerprint: 'low_current' }],
      alerts: [
        {
          id: 'alert-both',
          stringId: 's-both',
          status: 'open',
          severity: 'high',
          recoveredAt: null,
        },
      ],
    })

    const cell = screen.getByRole('link', { name: 'PV-BOTH, In range' })
    expect(cell).toHaveAttribute('data-flags', 'low_current')
    expect(cell).toHaveAttribute('data-alerts', 'Alert high')
    expect(cell.querySelector('.aim-cell-alarm')).not.toBeNull()
    expect(cell.querySelector('.aim-cell-flag')).not.toBeNull()
  })

  it('keeps a recovered alert on the badge and skips a resolved alert', () => {
    renderHeatmap({
      strings: [
        { id: 's-recovered', code: 'PV-RECOVERED', monitored: true, deviationRatio: 1 },
        { id: 's-resolved', code: 'PV-RESOLVED', monitored: true, deviationRatio: 1 },
      ],
      flags: [{ stringId: 's-resolved', fingerprint: 'high_current' }],
      alerts: [
        {
          id: 'alert-recovered',
          stringId: 's-recovered',
          status: 'acknowledged',
          severity: 'medium',
          recoveredAt: '2026-10-22T08:00:00Z',
        },
        {
          id: 'alert-resolved',
          stringId: 's-resolved',
          status: 'resolved',
          severity: 'low',
          recoveredAt: null,
        },
      ],
    })

    const recovered = screen.getByRole('link', { name: 'PV-RECOVERED, In range' })
    expect(recovered).toHaveAttribute('data-alerts', 'Alert Recovered medium')
    expect(recovered.querySelector('.aim-cell-alarm')).toBeNull()
    const resolved = screen.getByRole('link', { name: 'PV-RESOLVED, In range' })
    expect(resolved).toHaveAttribute('data-flags', 'high_current')
    expect(resolved).not.toHaveAttribute('data-alerts')
  })

  it('exposes the expected series and an abnormal marker from the chart fixture', () => {
    renderChart(
      <StringChart
        readings={chartFixture.readings}
        environment={chartFixture.environment}
        evaluations={chartFixture.evaluations}
        timeZone="Asia/Colombo"
      />,
    )

    const chart = screen.getByTestId('string-chart')
    expect(chart).toHaveAttribute('data-current-series', chartFixture.currentSeries)
    expect(chart).toHaveAttribute('data-expected-series', chartFixture.expectedSeries)
    expect(chart).toHaveAttribute('data-irradiance-series', chartFixture.irradianceSeries)
    expect(chartFixture.expectedSeries).toBe('9.5||8')
    expect(chart.querySelector('[data-marker="abnormal"]')).not.toBeNull()
    const readout = screen.getByRole('region', { name: 'Latest point' })
    expect(readout).toHaveTextContent('Current 8 A')
    expect(readout).toHaveTextContent('Voltage 412 V')
    expect(readout).toHaveTextContent('Baseline level: string')
    expect(readout).toHaveTextContent('Baseline confidence: high')
    expect(screen.getByRole('columnheader', { name: 'Current' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '4.2 A' })).toBeInTheDocument()
  })

  it('says there are no readings when the chart range is empty', () => {
    renderChart(
      <StringChart readings={[]} environment={[]} evaluations={[]} timeZone="Asia/Colombo" />,
    )

    expect(screen.getByText('No readings in this range')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Latest point' })).not.toBeInTheDocument()
  })

  it('shows the string reading on hover in the reading line', () => {
    renderHeatmap({
      strings: [
        {
          id: 's-amps',
          code: 'PV-AMPS',
          monitored: true,
          deviationRatio: 0.5,
          currentA: 4.2,
          expectedCurrentA: 8.4,
          voltageV: 410,
          quality: 'valid',
          observedAt: '2026-09-29T05:35:00Z',
        },
      ],
      flags: [{ stringId: 's-amps', fingerprint: 'low_current' }],
    })

    const cell = screen.getByRole('link', { name: 'PV-AMPS, Low' })
    expect(cell).toHaveAttribute('title', 'PV-AMPS · Low · 4.2 A / exp 8.4 A · ratio 0.50 · 410 V')
    expect(cell).toHaveTextContent('')
    expect(screen.getByText('In range 0, high 0, low 1, no baseline 0, not monitored 0')).toBeInTheDocument()
    fireEvent.mouseEnter(cell)
    const line = screen.getByText(/^PV-AMPS · Low/)
    expect(line).toHaveTextContent('4.2 A / exp 8.4 A')
    expect(line).toHaveTextContent('410 V')
    expect(line).toHaveTextContent('Flag low_current')
  })

  it('keeps a cell when voltage is missing', () => {
    renderHeatmap({
      strings: [
        {
          id: 's-nov',
          code: 'PV-NOV',
          monitored: true,
          deviationRatio: 1,
          currentA: 3,
          voltageV: null,
        },
      ],
    })

    const cell = screen.getByRole('link', { name: 'PV-NOV, In range' })
    expect(cell).toHaveAttribute('title', 'PV-NOV · In range · 3 A · ratio 1.00')
  })

  it('names a monitored string without any stored reading No data, not No baseline', () => {
    renderHeatmap({
      strings: [
        { id: 's-gap', code: 'PV-GAP', monitored: true, deviationRatio: null, observedAt: null },
        { id: 's-nb', code: 'PV-NB', monitored: true, deviationRatio: null, observedAt: '2026-10-27T12:00:00Z' },
      ],
    })

    expect(screen.getByRole('link', { name: 'PV-GAP, No data' })).toHaveAttribute('data-tone', 'no-data')
    expect(screen.getByRole('link', { name: 'PV-NB, No baseline' })).toHaveAttribute('data-tone', 'no-baseline')
    const tally = heatmapTally(
      [
        { monitored: true, deviationRatio: null, observedAt: null },
        { monitored: true, deviationRatio: null, observedAt: '2026-10-27T12:00:00Z' },
      ],
      0.6,
      1.4,
    )
    expect(tally.noData).toBe(1)
    expect(tally.noBaseline).toBe(1)
    expect(formatTally(tally)).toContain('no data 1')
  })

  it('words the night and no-baseline snapshot notices', () => {
    const zone = 'Asia/Colombo'
    expect(snapshotNotice({ state: 'live', reason: null, as_of: '2026-10-27T06:00:00Z' }, zone)).toBeNull()
    expect(snapshotNotice(undefined, zone)).toBeNull()
    expect(
      snapshotNotice({ state: 'last_daylight', reason: 'outside_daylight', as_of: '2026-10-27T12:30:00Z' }, zone),
    ).toBe('Outside daylight hours · showing last daylight cycle (27 Oct, 18:00)')
    expect(
      snapshotNotice({ state: 'last_daylight', reason: 'no_baseline_for_hour', as_of: '2026-10-27T05:30:00Z' }, zone),
    ).toBe('No baseline for this hour · showing last daylight cycle (27 Oct, 11:00)')
    expect(snapshotNotice({ state: 'none', reason: 'outside_daylight', as_of: null }, zone)).toBe(
      'Outside daylight hours · no daylight cycle with a baseline in the last 7 days',
    )
    expect(snapshotNotice({ state: 'none', reason: null, as_of: null }, zone)).toBe('No string readings stored yet')
  })

  it('renders the heatmap legend labels', () => {
    render(
      <MantineProvider theme={theme}>
        <HeatmapLegend />
      </MantineProvider>,
    )

    expect(screen.getByText('Not monitored')).toBeInTheDocument()
    expect(screen.getByText('No baseline')).toBeInTheDocument()
    expect(screen.getByText('No data')).toBeInTheDocument()
    expect(screen.getByText('In range')).toBeInTheDocument()
    expect(screen.getByText('Low')).toBeInTheDocument()
    expect(screen.getByText('High')).toBeInTheDocument()
  })

  it('ends a stale chart range on the stored instant and keeps a recent instant on now', () => {
    const now = new Date('2026-10-27T08:00:00.000Z')
    const stale = new Date('2026-09-29T05:35:00.000Z')
    const staleRange = chartRange('24h', now, stale)
    expect(staleRange.to).toBe('2026-09-29T05:35:00.000Z')
    expect(Date.parse(staleRange.to) - Date.parse(staleRange.from)).toBe(24 * 60 * 60 * 1000)
    expect(chartRangeEndsAtNow('24h', now, stale)).toBe(false)

    const recent = new Date(now.getTime() - 30 * 60 * 1000)
    const liveRange = chartRange('24h', now, recent)
    expect(liveRange.to).toBe(now.toISOString())
    expect(chartRangeEndsAtNow('24h', now, recent)).toBe(true)
  })
})
