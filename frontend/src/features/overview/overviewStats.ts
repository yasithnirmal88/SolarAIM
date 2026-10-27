import { DAY_MS } from '../../lib/time.ts'

export interface SeverityCounts {
  high: number
  medium: number
  low: number
  other: number
}

export function countBySeverity(alerts: readonly { severity: string }[]): SeverityCounts {
  const counts: SeverityCounts = { high: 0, medium: 0, low: 0, other: 0 }
  for (const alert of alerts) {
    if (alert.severity === 'high' || alert.severity === 'medium' || alert.severity === 'low') {
      counts[alert.severity] += 1
    } else {
      counts.other += 1
    }
  }
  return counts
}

export function addSeverity(left: SeverityCounts, right: SeverityCounts): SeverityCounts {
  return {
    high: left.high + right.high,
    medium: left.medium + right.medium,
    low: left.low + right.low,
    other: left.other + right.other,
  }
}

export function latestIrradiance(
  items: readonly { observed_at: string; irradiance_w_m2: number | null }[],
): number | null {
  const first = items[0]
  if (first === undefined) {
    return null
  }
  let latest = first
  for (const item of items) {
    if (Date.parse(item.observed_at) > Date.parse(latest.observed_at)) {
      latest = item
    }
  }
  return latest.irradiance_w_m2
}

export function recentAlerts<T extends { confirmed_at: string }>(
  items: readonly T[],
  total: number,
  nowMs: number,
): { alerts: T[]; truncated: boolean } {
  const cutoff = nowMs - DAY_MS
  const alerts = items.filter((item) => {
    const confirmed = Date.parse(item.confirmed_at)
    return !Number.isNaN(confirmed) && confirmed >= cutoff && confirmed <= nowMs
  })
  let oldest: number | null = null
  for (const item of items) {
    const confirmed = Date.parse(item.confirmed_at)
    if (Number.isNaN(confirmed)) {
      continue
    }
    if (oldest === null || confirmed < oldest) {
      oldest = confirmed
    }
  }
  const truncated = total > items.length && oldest !== null && oldest >= cutoff
  return { alerts, truncated }
}

export function severityPageTruncated(total: number, itemCount: number): boolean {
  return total > itemCount
}

export function newestConfirmedAt(items: readonly { confirmed_at: string }[]): Date | null {
  let newest: number | null = null
  for (const item of items) {
    const confirmed = Date.parse(item.confirmed_at)
    if (Number.isNaN(confirmed)) {
      continue
    }
    if (newest === null || confirmed > newest) {
      newest = confirmed
    }
  }
  return newest === null ? null : new Date(newest)
}

const SEVERITY_RANK: Record<string, number> = { high: 0, medium: 1, low: 2 }

/**
 * Active alarms, the same set the header "Open alarms" counts: unacknowledged (open) plus
 * acknowledged but not yet resolved. Highest priority first, then newest confirmation.
 */
export function activeAlarms<T extends { id: string; severity: string; confirmed_at: string }>(
  open: readonly T[],
  acknowledged: readonly T[],
): T[] {
  const seen = new Set<string>()
  const merged: T[] = []
  for (const alert of [...open, ...acknowledged]) {
    if (!seen.has(alert.id)) {
      seen.add(alert.id)
      merged.push(alert)
    }
  }
  return merged.sort(
    (left, right) =>
      (SEVERITY_RANK[left.severity] ?? 3) - (SEVERITY_RANK[right.severity] ?? 3) ||
      Date.parse(right.confirmed_at) - Date.parse(left.confirmed_at),
  )
}
