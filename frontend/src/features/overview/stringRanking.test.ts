import { describe, expect, it } from 'vitest'
import { rankLowestStrings, stringShortLabel, type RankingReading, type RankingString } from './stringRanking.ts'

const RULES = { zeroCurrentA: 0.2, minIrradianceWm2: 200, staleToleranceMinutes: 15 }
const INVERTERS = [
  { id: 'inv-1', code: 'mdb1-inverter-01' },
  { id: 'inv-2', code: 'mdb1-inverter-02' },
]
const AT = '2026-09-29T05:35:00.000Z'

function str(id: string, inverter: string, input: number, monitored = true): RankingString {
  return {
    id,
    inverter_id: inverter,
    code: `mdb1-inverter-0${inverter.slice(-1)}-pv${String(input).padStart(2, '0')}`,
    monitored,
    input_index: input,
  }
}

function reading(id: string, ratio: number | null, expected: number | null = 8, at = AT): RankingReading {
  return { string_id: id, observed_at: at, expected_current_a: expected, deviation_ratio: ratio }
}

describe('stringShortLabel', () => {
  it('uses the inverter number and input index', () => {
    expect(stringShortLabel(str('s', 'inv-1', 5), 'mdb1-inverter-01')).toBe('INV-01 PV05')
    expect(stringShortLabel({ id: 's', inverter_id: 'x', code: 'custom', monitored: true }, undefined)).toBe('custom')
  })
})

describe('rankLowestStrings', () => {
  const strings = [[str('a', 'inv-1', 1), str('b', 'inv-1', 2), str('c', 'inv-1', 3, false)], [str('d', 'inv-2', 4)]]

  it('ranks the lowest ratios with short labels and skips unmonitored strings', () => {
    const ranking = rankLowestStrings(
      INVERTERS,
      strings,
      [reading('a', 1.1), reading('b', 0.42), reading('c', 0.01), reading('d', 0.9)],
      654,
      RULES,
    )
    expect(ranking).toEqual({
      kind: 'ranked',
      items: [
        { code: 'mdb1-inverter-01-pv02', label: 'INV-01 PV02', ratio: 0.42 },
        { code: 'mdb1-inverter-02-pv04', label: 'INV-02 PV04', ratio: 0.9 },
        { code: 'mdb1-inverter-01-pv01', label: 'INV-01 PV01', ratio: 1.1 },
      ],
    })
  })

  it('does not rank at night or dawn, when every string would read 0.00', () => {
    // Regression: at 18:20 every current was 0 A against a small low-light baseline, so the card
    // listed pv01-pv05 of inverter 01 at 0.00 although no string was faulty.
    const readings = [reading('a', 0, 0.3), reading('b', 0, 0.3), reading('d', 0, 0.3)]
    expect(rankLowestStrings(INVERTERS, strings, readings, 105, RULES)).toEqual({
      kind: 'low-irradiance',
      irradiance: 105,
    })
    expect(rankLowestStrings(INVERTERS, strings, readings, null, RULES)).toEqual({ kind: 'no-environment' })
  })

  it('skips an insufficient baseline and a reading older than the latest cycle', () => {
    const readings = [
      reading('a', 0, 0.05),
      reading('b', 0.3, 8, '2026-09-29T05:15:00.000Z'),
      reading('d', 0.95),
    ]
    const ranking = rankLowestStrings(INVERTERS, strings, readings, 800, RULES)
    expect(ranking).toEqual({
      kind: 'ranked',
      items: [{ code: 'mdb1-inverter-02-pv04', label: 'INV-02 PV04', ratio: 0.95 }],
    })
    expect(rankLowestStrings(INVERTERS, strings, [reading('a', null)], 800, RULES)).toEqual({ kind: 'none-eligible' })
    expect(rankLowestStrings(INVERTERS, strings, [], 800, RULES)).toEqual({ kind: 'no-readings' })
  })
})
