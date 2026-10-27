import { MantineProvider } from '@mantine/core'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { theme } from '../../app/theme.ts'
import chartFixture from './fixtures/chart.json' with { type: 'json' }
import { chartRange, chartRangeEndsAtNow } from './chartData.ts'
import { HeatmapGrid, HeatmapLegend } from './HeatmapGrid.tsx'
import {
  HIGH_COLOUR,
  NORMAL_COLOUR,
  NO_BASELINE_COLOUR,
  UNMONITORED_COLOUR,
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

function lightness(colour: string | null): number {
  const match = /^hsl\(0 74% (\d+)%\)$/.exec(colour ?? '')
  if (match?.[1] === undefined) {
    throw new Error(`expected a low red, got ${colour ?? 'nothing'}`)
  }
  return Number(match[1])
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

    const low = screen.getByRole('link', { name: 'PV-LOW, Low current' })
    const deeper = screen.getByRole('link', { name: 'PV-DEEP, Low current' })
    expect(low).toHaveAttribute('data-tone', 'low')
    expect(low.getAttribute('data-colour')).toMatch(/^hsl\(0 74% \d+%\)$/)
    expect(lightness(deeper.getAttribute('data-colour'))).toBeLessThan(lightness(low.getAttribute('data-colour')))
  })

  it('keeps a ratio of 0.5 inside the band when the low threshold is 0.40', () => {
    renderHeatmap({
      strings: [{ id: 's-mid', code: 'PV-MID', monitored: true, deviationRatio: 0.5 }],
      lowRatio: 0.4,
      highRatio: 1.4,
    })

    expect(screen.getByRole('link', { name: 'PV-MID, Within range' })).toHaveAttribute('data-tone', 'normal')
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

    expect(screen.getByRole('link', { name: 'PV-LOW-EDGE, Within range' })).toHaveAttribute(
      'data-colour',
      NORMAL_COLOUR,
    )
    expect(screen.getByRole('link', { name: 'PV-HIGH-EDGE, Within range' })).toHaveAttribute(
      'data-colour',
      NORMAL_COLOUR,
    )
    const high = screen.getByRole('link', { name: 'PV-HIGH, High current' })
    expect(high).toHaveAttribute('data-tone', 'high')
    expect(high).toHaveAttribute('data-colour', HIGH_COLOUR)
  })

  it('names a null ratio on a monitored string No baseline', () => {
    renderHeatmap({
      strings: [{ id: 's-none', code: 'PV-NONE', monitored: true, deviationRatio: null }],
    })

    const cell = screen.getByRole('link', { name: 'PV-NONE, No baseline' })
    expect(within(cell).getByText('No baseline')).toBeInTheDocument()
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
    expect(within(cell).getByText('Not monitored')).toBeInTheDocument()
    expect(within(cell).queryByText('Flag')).not.toBeInTheDocument()
    expect(within(cell).queryByText('Alert')).not.toBeInTheDocument()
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

    const cell = screen.getByRole('link', { name: 'PV-BOTH, Within range' })
    expect(within(cell).getByText('Flag')).toBeInTheDocument()
    expect(within(cell).getByText('Alert')).toBeInTheDocument()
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

    expect(
      within(screen.getByRole('link', { name: 'PV-RECOVERED, Within range' })).getByText('Alert Recovered'),
    ).toBeInTheDocument()
    const resolved = screen.getByRole('link', { name: 'PV-RESOLVED, Within range' })
    expect(within(resolved).getByText('Flag')).toBeInTheDocument()
    expect(within(resolved).queryByText(/Alert/)).not.toBeInTheDocument()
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

  it('shows string amps on the cell and voltage in the tooltip', async () => {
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

    const cell = screen.getByRole('link', { name: 'PV-AMPS, Low current' })
    expect(cell).toHaveTextContent('4.2 A')
    expect(cell).toHaveTextContent('0.50')
    expect(screen.getByText('In range 0, high 0, low 1, no baseline 0, not monitored 0')).toBeInTheDocument()
    fireEvent.mouseEnter(cell)
    expect(await screen.findByText('Voltage 410 V')).toBeInTheDocument()
    expect(screen.getByText('Expected 8.4 A')).toBeInTheDocument()
    expect(screen.getByText('Flag low_current')).toBeInTheDocument()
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

    const cell = screen.getByRole('link', { name: 'PV-NOV, Within range' })
    expect(cell).toHaveTextContent('3 A')
    expect(cell).toHaveTextContent('1.00')
  })

  it('renders the heatmap legend labels', () => {
    render(
      <MantineProvider theme={theme}>
        <HeatmapLegend />
      </MantineProvider>,
    )

    expect(screen.getByText('Not monitored')).toBeInTheDocument()
    expect(screen.getByText('No baseline')).toBeInTheDocument()
    expect(screen.getByText('Within range')).toBeInTheDocument()
    expect(screen.getByText('Low (deepens as the ratio falls)')).toBeInTheDocument()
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
