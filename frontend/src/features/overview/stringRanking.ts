import { lowestStringRatios } from './conditions.ts'

export interface RankingString {
  readonly id: string
  readonly inverter_id: string
  readonly code: string
  readonly monitored: boolean
  readonly input_index?: number | null
}

export interface RankingInverter {
  readonly id: string
  readonly code: string
}

export interface RankingReading {
  readonly string_id: string
  readonly observed_at: string
  readonly expected_current_a?: number | null
  readonly deviation_ratio?: number | null
}

export interface RankingRules {
  /** Detection `zero_current_a`: an expected current at or below it is an insufficient baseline. */
  readonly zeroCurrentA: number
  /** Detection `eval_min_irradiance_w_m2`: below it detection treats the cycle as night. */
  readonly minIrradianceWm2: number
  /** Detection `stale_tolerance_minutes`, measured back from the newest string reading. */
  readonly staleToleranceMinutes: number
}

export interface RankedString {
  readonly code: string
  readonly label: string
  readonly ratio: number
}

export type StringRanking =
  | { readonly kind: 'ranked'; readonly items: readonly RankedString[] }
  | { readonly kind: 'no-readings' }
  | { readonly kind: 'no-environment' }
  | { readonly kind: 'low-irradiance'; readonly irradiance: number }
  | { readonly kind: 'none-eligible' }

function trailingNumber(code: string): number | null {
  const match = /(\d+)$/.exec(code)
  return match === null ? null : Number(match[1])
}

function pad2(value: number): string {
  return String(value).padStart(2, '0')
}

/** Short label such as "INV-01 PV05". Falls back to the string code when the parts are unknown. */
export function stringShortLabel(item: RankingString, inverterCode: string | undefined): string {
  const inverterNumber = inverterCode === undefined ? null : trailingNumber(inverterCode)
  const input = item.input_index ?? trailingNumber(item.code)
  if (inverterNumber === null || input === null) {
    return item.code
  }
  return `INV-${pad2(inverterNumber)} PV${pad2(input)}`
}

/**
 * The lowest actual / expected current ratios in the latest cycle, using the same gates as
 * detection: monitored, a reading from the newest cycle, daylight irradiance, and an expected
 * current above `zeroCurrentA`. Without them, night or dawn readings rank every string at 0.00.
 */
export function rankLowestStrings(
  inverters: readonly RankingInverter[],
  stringLists: readonly (readonly RankingString[] | undefined)[],
  readings: readonly RankingReading[] | undefined,
  irradiance: number | null | undefined,
  rules: RankingRules,
  limit = 5,
): StringRanking {
  if (readings === undefined || readings.length === 0) {
    return { kind: 'no-readings' }
  }
  if (irradiance === null || irradiance === undefined) {
    return { kind: 'no-environment' }
  }
  if (irradiance < rules.minIrradianceWm2) {
    return { kind: 'low-irradiance', irradiance }
  }
  let newest = Number.NEGATIVE_INFINITY
  for (const reading of readings) {
    const at = Date.parse(reading.observed_at)
    if (Number.isFinite(at) && at > newest) {
      newest = at
    }
  }
  const oldestAllowed = newest - rules.staleToleranceMinutes * 60_000
  const byId = new Map(readings.map((reading) => [reading.string_id, reading]))
  const inverterCodes = new Map(inverters.map((inverter) => [inverter.id, inverter.code]))
  const rows: RankedString[] = []
  for (const list of stringLists) {
    if (list === undefined) {
      continue
    }
    for (const item of list) {
      const reading = byId.get(item.id)
      if (!item.monitored || reading === undefined) {
        continue
      }
      const ratio = reading.deviation_ratio
      const expected = reading.expected_current_a
      const at = Date.parse(reading.observed_at)
      if (
        ratio === null ||
        ratio === undefined ||
        expected === null ||
        expected === undefined ||
        expected <= rules.zeroCurrentA ||
        !Number.isFinite(at) ||
        at < oldestAllowed
      ) {
        continue
      }
      rows.push({ code: item.code, label: stringShortLabel(item, inverterCodes.get(item.inverter_id)), ratio })
    }
  }
  if (rows.length === 0) {
    return { kind: 'none-eligible' }
  }
  return { kind: 'ranked', items: lowestStringRatios(rows, limit) }
}
