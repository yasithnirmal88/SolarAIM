export const DEFAULT_LOW_CURRENT_RATIO = 0.6
export const DEFAULT_HIGH_CURRENT_RATIO = 1.4
/** Backend defaults for the detection eligibility gates (app/core/config.py). */
export const DEFAULT_ZERO_CURRENT_A = 0.2
export const DEFAULT_EVAL_MIN_IRRADIANCE_W_M2 = 200
export const DEFAULT_STALE_TOLERANCE_MINUTES = 15

/* Grey HMI palette: only deviations carry colour. */
export const UNMONITORED_COLOUR = '#ffffff'
export const NO_BASELINE_COLOUR = '#e9ebee'
export const NORMAL_COLOUR = '#c3c9d0'
export const LOW_COLOUR = '#d06a12'
export const HIGH_COLOUR = '#2b78b5'

const TEXT_COLOUR = '#1b1f24'

export const FLAG_BADGE_LABEL = 'Flag'

export const FLAG_EXPLANATION =
  'A flag becomes an alert only if the same fingerprint is seen again on the next consecutive cycle. A normal or ineligible cycle clears it. Missing, stale, or invalid readings never confirm it.'

export type HeatmapTone = 'unmonitored' | 'no-baseline' | 'low' | 'normal' | 'high'

export interface HeatmapToneStyle {
  tone: HeatmapTone
  label: string
  background: string
  color: string
  showBadges: boolean
}

export interface HeatmapStringModel {
  id: string
  code: string
  monitored: boolean
  deviationRatio: number | null
  currentA?: number | null
  expectedCurrentA?: number | null
  voltageV?: number | null
  quality?: string | null
  observedAt?: string | null
}

export interface HeatmapTally {
  inRange: number
  high: number
  low: number
  noBaseline: number
  notMonitored: number
}

export interface HeatmapGroupModel {
  id: string
  name: string
  code: string
  strings: HeatmapStringModel[]
}

export interface HeatmapFlagModel {
  stringId: string
  fingerprint: string
}

export interface HeatmapAlertModel {
  id: string
  stringId: string
  status: string
  severity: string
  recoveredAt: string | null
}

export function heatmapStyle(
  monitored: boolean,
  deviationRatio: number | null,
  lowRatio: number,
  highRatio: number,
): HeatmapToneStyle {
  if (!monitored) {
    return {
      tone: 'unmonitored',
      label: 'Not monitored',
      background: UNMONITORED_COLOUR,
      color: TEXT_COLOUR,
      showBadges: false,
    }
  }
  if (deviationRatio === null) {
    return {
      tone: 'no-baseline',
      label: 'No baseline',
      background: NO_BASELINE_COLOUR,
      color: TEXT_COLOUR,
      showBadges: true,
    }
  }
  if (deviationRatio < lowRatio) {
    return {
      tone: 'low',
      label: 'Low',
      background: LOW_COLOUR,
      color: '#ffffff',
      showBadges: true,
    }
  }
  if (deviationRatio > highRatio) {
    return {
      tone: 'high',
      label: 'High',
      background: HIGH_COLOUR,
      color: TEXT_COLOUR,
      showBadges: true,
    }
  }
  return {
    tone: 'normal',
    label: 'In range',
    background: NORMAL_COLOUR,
    color: TEXT_COLOUR,
    showBadges: true,
  }
}

export function heatmapTally(
  strings: readonly { monitored: boolean; deviationRatio: number | null }[],
  lowRatio: number,
  highRatio: number,
): HeatmapTally {
  const tally: HeatmapTally = { inRange: 0, high: 0, low: 0, noBaseline: 0, notMonitored: 0 }
  for (const string of strings) {
    const tone = heatmapStyle(string.monitored, string.deviationRatio, lowRatio, highRatio).tone
    if (tone === 'normal') {
      tally.inRange += 1
    } else if (tone === 'high') {
      tally.high += 1
    } else if (tone === 'low') {
      tally.low += 1
    } else if (tone === 'no-baseline') {
      tally.noBaseline += 1
    } else {
      tally.notMonitored += 1
    }
  }
  return tally
}

export function formatTally(tally: HeatmapTally): string {
  return `In range ${tally.inRange}, high ${tally.high}, low ${tally.low}, no baseline ${tally.noBaseline}, not monitored ${tally.notMonitored}`
}

export function formatElectrical(value: number, unit: string): string {
  return `${new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(value)} ${unit}`
}

export function alertBadgeText(recoveredAt: string | null): string {
  return recoveredAt === null ? 'Alert' : 'Alert Recovered'
}

export function alertSeverityColor(severity: string): string {
  if (severity === 'high') {
    return 'red'
  }
  if (severity === 'medium') {
    return 'orange'
  }
  if (severity === 'low') {
    return 'yellow'
  }
  return 'gray'
}

export function configNumber(
  items: readonly { key: string; value: unknown }[],
  key: string,
  fallback: number,
): number {
  const item = items.find((entry) => entry.key === key)
  if (item === undefined) {
    return fallback
  }
  const value =
    typeof item.value === 'number'
      ? item.value
      : typeof item.value === 'string'
        ? Number(item.value)
        : Number.NaN
  return Number.isFinite(value) ? value : fallback
}

const RATIO_MIN = 0.3
const RATIO_MAX = 1.5

function mix(from: readonly number[], to: readonly number[], t: number): string {
  const channel = (index: number) => Math.round((from[index] ?? 0) + ((to[index] ?? 0) - (from[index] ?? 0)) * t)
  return `rgb(${channel(0)} ${channel(1)} ${channel(2)})`
}

/**
 * Ratio mode: a continuous scale from 0.30 (deep orange) through 1.00 (grey)
 * to 1.50 (deep blue). Classification and thresholds are unchanged.
 */
export function ratioColour(ratio: number): string {
  const grey = [0xc3, 0xc9, 0xd0]
  const clamped = Math.min(RATIO_MAX, Math.max(RATIO_MIN, ratio))
  if (clamped < 1) {
    return mix(grey, [0xb0, 0x52, 0x00], (1 - clamped) / (1 - RATIO_MIN))
  }
  return mix(grey, [0x1a, 0x5a, 0x94], (clamped - 1) / (RATIO_MAX - 1))
}

export function median(values: readonly number[]): number | null {
  if (values.length === 0) {
    return null
  }
  const sorted = [...values].sort((left, right) => left - right)
  const middle = Math.floor(sorted.length / 2)
  if (sorted.length % 2 === 1) {
    return sorted[middle] ?? null
  }
  return ((sorted[middle - 1] ?? 0) + (sorted[middle] ?? 0)) / 2
}
