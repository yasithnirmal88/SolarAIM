import { describe, expect, it } from 'vitest'
import { activeAlarms, addSeverity, countBySeverity } from './overviewStats.ts'

const alarm = (id: string, severity: string, confirmed_at: string) => ({ id, severity, confirmed_at })

describe('activeAlarms', () => {
  it('lists open and acknowledged alarms by priority, then newest first', () => {
    const open = [alarm('a', 'low', '2026-10-06T06:00:00Z'), alarm('b', 'high', '2026-10-06T05:00:00Z')]
    const acknowledged = [alarm('c', 'high', '2026-10-06T07:00:00Z'), alarm('d', 'medium', '2026-10-01T00:00:00Z')]
    expect(activeAlarms(open, acknowledged).map((item) => item.id)).toEqual(['c', 'b', 'd', 'a'])
  })

  it('matches the header count for the same pages', () => {
    const open = [alarm('a', 'high', '2026-10-06T06:00:00Z'), alarm('b', 'high', '2026-10-06T05:00:00Z')]
    const acknowledged = [alarm('c', 'other', '2026-10-06T07:00:00Z')]
    const severity = addSeverity(countBySeverity(open), countBySeverity(acknowledged))
    expect(activeAlarms(open, acknowledged)).toHaveLength(severity.high + severity.medium + severity.low + severity.other)
  })

  it('does not list an alarm twice when it moves between pages mid-refresh', () => {
    expect(activeAlarms([alarm('a', 'high', '2026-10-06T06:00:00Z')], [alarm('a', 'high', '2026-10-06T06:00:00Z')])).toHaveLength(1)
  })
})
