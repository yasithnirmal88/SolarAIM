import { describe, expect, it } from 'vitest'
import { isShelved, shelvedText } from './shelf.ts'

describe('shelf', () => {
  const now = new Date('2026-10-28T06:00:00Z')

  it('is shelved only while shelved_until is in the future', () => {
    expect(isShelved({ shelved_until: '2026-10-28T07:59:00Z' }, now)).toBe(true)
    expect(isShelved({ shelved_until: '2026-10-28T06:00:00Z' }, now)).toBe(false)
    expect(isShelved({ shelved: true, shelved_until: '2026-10-28T05:00:00Z' }, now)).toBe(false)
    expect(isShelved({ shelved_until: null }, now)).toBe(false)
    expect(isShelved({}, now)).toBe(false)
    expect(isShelved({ shelved_until: 'not a date' }, now)).toBe(false)
  })

  it('describes the shelf in the plant zone', () => {
    expect(shelvedText({ shelved_until: '2026-10-28T08:00:00Z' }, 'Asia/Colombo', now)).toBe(
      'Shelved until 28 Oct, 13:30',
    )
    expect(shelvedText({ shelved_until: '2026-10-28T05:00:00Z' }, 'Asia/Colombo', now)).toBeNull()
  })
})
