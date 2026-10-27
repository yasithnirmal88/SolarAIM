import { describe, expect, it } from 'vitest'
import { lowestStringRatios, skyLabel } from './conditions.ts'

describe('skyLabel', () => {
  it('names the light from irradiance', () => {
    expect(skyLabel(null)).toBe('No environment')
    expect(skyLabel(810)).toBe('Bright')
    expect(skyLabel(400)).toBe('Moderate')
    expect(skyLabel(80)).toBe('Low light')
  })
})

describe('lowestStringRatios', () => {
  it('keeps the lowest ratios and breaks ties by code', () => {
    expect(
      lowestStringRatios(
        [
          { code: 'PV12', ratio: 0.6 },
          { code: 'PV07', ratio: 0.81 },
          { code: 'PV02', ratio: 0.6 },
        ],
        2,
      ),
    ).toEqual([
      { code: 'PV02', ratio: 0.6 },
      { code: 'PV12', ratio: 0.6 },
    ])
  })
})
