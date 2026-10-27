import { useComputedColorScheme } from '@mantine/core'

/** Recharts needs literal colours, so the chart palette mirrors the CSS tokens per colour scheme. */
export interface ChartPalette {
  readonly line: string
  readonly areaTop: string
  readonly areaBottom: string
  readonly expected: string
  readonly bar: string
  readonly grid: string
  readonly axis: string
  readonly cursor: string
  readonly tooltipBg: string
  readonly tooltipBorder: string
  readonly tooltipInk: string
  readonly secondary: string
}

export const lightChartPalette: ChartPalette = {
  line: '#0e7c86',
  areaTop: 'rgba(14, 124, 134, 0.32)',
  areaBottom: 'rgba(14, 124, 134, 0.02)',
  expected: '#6b7587',
  bar: '#5fa9b0',
  grid: '#eceff3',
  axis: '#6b7587',
  cursor: '#94a0b2',
  tooltipBg: '#ffffff',
  tooltipBorder: '#dde2e9',
  tooltipInk: '#172033',
  secondary: '#8a94a6',
}

export const darkChartPalette: ChartPalette = {
  line: '#2bb5bf',
  areaTop: 'rgba(43, 181, 191, 0.30)',
  areaBottom: 'rgba(43, 181, 191, 0.02)',
  expected: '#97a3b6',
  bar: '#3a8f97',
  grid: '#243247',
  axis: '#97a3b6',
  cursor: '#5d6b81',
  tooltipBg: '#16233a',
  tooltipBorder: '#2a3a52',
  tooltipInk: '#e6ebf2',
  secondary: '#7d8aa0',
}

export function useChartPalette(): ChartPalette {
  const scheme = useComputedColorScheme('light', { getInitialValueInEffect: false })
  return scheme === 'dark' ? darkChartPalette : lightChartPalette
}
