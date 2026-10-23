export const DEFAULT_LOW_CURRENT_RATIO = 0.6
export const DEFAULT_HIGH_CURRENT_RATIO = 1.4

export const UNMONITORED_COLOUR = '#ced4da'
export const NO_BASELINE_COLOUR = '#d0ebff'
export const NORMAL_COLOUR = '#69db7c'
export const HIGH_COLOUR = '#f59f00'

const TEXT_COLOUR = '#1a1b1e'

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
    const paint = lowPaint(deviationRatio, lowRatio)
    return {
      tone: 'low',
      label: 'Low current',
      background: paint.background,
      color: paint.color,
      showBadges: true,
    }
  }
  if (deviationRatio > highRatio) {
    return {
      tone: 'high',
      label: 'High current',
      background: HIGH_COLOUR,
      color: TEXT_COLOUR,
      showBadges: true,
    }
  }
  return {
    tone: 'normal',
    label: 'Within range',
    background: NORMAL_COLOUR,
    color: TEXT_COLOUR,
    showBadges: true,
  }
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

function lowPaint(ratio: number, lowRatio: number): { background: string; color: string } {
  const span = lowRatio > 0 ? lowRatio : 1
  const depth = Math.min(1, Math.max(0, (lowRatio - ratio) / span))
  const lightness = Math.round(78 - depth * 38)
  return {
    background: `hsl(0 74% ${lightness}%)`,
    color: lightness < 55 ? '#ffffff' : TEXT_COLOUR,
  }
}
