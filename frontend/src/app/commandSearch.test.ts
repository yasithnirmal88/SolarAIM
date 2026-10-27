import { describe, expect, it } from 'vitest'
import { searchCommands, type CommandEntry } from './commandSearch.ts'

const entries: CommandEntry[] = [
  { id: 'p1', group: 'Pages', label: 'Overview', to: '/' },
  { id: 'p2', group: 'Pages', label: 'Alerts', to: '/alerts' },
  { id: 'i1', group: 'Inverters', label: 'mdb1-inverter-01', to: '/inverters?inverter=a', keywords: 'inverter heatmap' },
  { id: 's1', group: 'Strings', label: 'INV-01 PV03', detail: 'mdb1-inverter-01-pv03', to: '/strings/x', keywords: 'string' },
  { id: 'a1', group: 'Alerts', label: 'zero_current', detail: 'High · open · INV-01 PV03', to: '/alerts/1', keywords: 'alert high' },
]

describe('searchCommands', () => {
  it('lists only pages for an empty query', () => {
    expect(searchCommands(entries, '  ').map((entry) => entry.id)).toEqual(['p1', 'p2'])
  })

  it('matches every word across label, detail and keywords, in group order', () => {
    expect(searchCommands(entries, 'pv03').map((entry) => entry.id)).toEqual(['s1', 'a1'])
    expect(searchCommands(entries, 'high pv03').map((entry) => entry.id)).toEqual(['a1'])
    expect(searchCommands(entries, 'ALERT').map((entry) => entry.id)).toEqual(['p2', 'a1'])
  })

  it('caps each group', () => {
    const many: CommandEntry[] = Array.from({ length: 20 }, (_, index) => ({
      id: `s${String(index)}`,
      group: 'Strings',
      label: `PV${String(index)}`,
      to: '/',
    }))
    expect(searchCommands(many, 'pv', 8)).toHaveLength(8)
  })
})
