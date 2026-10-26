import { describe, expect, it } from 'vitest'
import { rememberStringId, shouldPersistQuery, STRING_DETAIL_BUDGET } from './persistenceBudget.ts'

const plant = '11111111-1111-4111-8111-111111111111'
const recent = ['string-10', 'string-9', 'string-8']
const inverters = ['inverter-2']

describe('query persistence budget', () => {
  it('keeps the overview, heatmap, flags, alerts, and maintenance', () => {
    const kept = [
      ['auth', 'me'],
      ['plants'],
      ['plants', plant],
      ['plants', plant, 'plant-reading'],
      ['plants', plant, 'environment', 'recent'],
      ['plants', plant, 'flags', { limit: 1 }],
      ['plants', plant, 'flags', 'all'],
      ['plants', plant, 'flags', { limit: 200 }],
      ['plants', plant, 'alerts', { limit: 200 }],
      ['plants', plant, 'alerts', { status: 'all', severity: 'all', limit: 200 }],
      ['plants', plant, 'alerts', { status: 'open', scope: 'all' }],
      ['plants', plant, 'latest'],
      ['plants', plant, 'inverters'],
      ['plants', plant, 'maintenance', { status: 'all', limit: 200 }],
      ['plants', plant, 'maintenance', 'all'],
      ['inverters', 'inverter-1', 'strings'],
      ['configuration', 'detection'],
      ['strings', 'string-10'],
      ['strings', 'string-10', 'chart', '24h'],
      ['inverters', 'inverter-2'],
    ]
    for (const queryKey of kept) {
      expect(shouldPersistQuery(queryKey, recent, inverters)).toBe(true)
    }
  })

  it('drops cycles, operations, other settings, users, and alert detail', () => {
    const dropped = [
      ['plants', plant, 'cycles', { limit: 50 }],
      ['operations', 'source-health'],
      ['operations', 'asset-mappings'],
      ['configuration', 'baseline'],
      ['configuration', 'notifications'],
      ['configuration', 'ingestion'],
      ['users'],
      ['alerts', 'alert-1'],
      ['alerts', 'alert-1', 'notifications'],
      ['strings', 'string-1'],
      ['inverters', 'inverter-9'],
    ]
    for (const queryKey of dropped) {
      expect(shouldPersistQuery(queryKey, recent, inverters)).toBe(false)
    }
  })

  it('keeps only the last 10 viewed strings', () => {
    const ids = Array.from({ length: 12 }, (_, index) => `string-${index}`)
    let current: string[] = []
    for (const id of ids) {
      current = rememberStringId(current, id)
    }
    expect(current).toHaveLength(STRING_DETAIL_BUDGET)
    expect(current[0]).toBe('string-11')
    expect(current).not.toContain('string-0')
    expect(current).not.toContain('string-1')
    expect(shouldPersistQuery(['strings', 'string-11', 'chart', '24h'], current, [])).toBe(true)
    expect(shouldPersistQuery(['strings', 'string-0'], current, [])).toBe(false)
  })

  it('moves a repeated string view to the front without growing the list', () => {
    const current = rememberStringId(
      ['string-c', 'string-b', 'string-a'],
      'string-a',
    )
    expect(current).toEqual(['string-a', 'string-c', 'string-b'])
  })
})
