import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'
import { beginAlertUpdate, restoreAlertCache, writeAlertResult, type AlertItem } from './alertCache.ts'

const plantId = '11111111-1111-4111-8111-111111111111'
const otherPlantId = '99999999-9999-4999-8999-999999999999'
const alertId = '44444444-4444-4444-8444-444444444441'
const otherAlertId = '44444444-4444-4444-8444-444444444442'

const alert: AlertItem = {
  id: alertId,
  string_id: '55555555-5555-4555-8555-555555555551',
  fingerprint: 'low_current',
  status: 'open',
  severity: 'high',
  first_detected_at: '2026-10-22T12:00:00Z',
  confirmed_at: '2026-10-22T12:10:00Z',
  last_seen_at: '2026-10-22T12:10:00Z',
  recovered_at: null,
  acknowledged_by: null,
  acknowledged_at: null,
  resolved_by: null,
  resolved_at: null,
  resolution_note: null,
  shelved: false,
}

describe('alert cache updates', () => {
  it('patches every cached copy, keeps the timeline, and restores it after a failure', async () => {
    const timeline = [{ id: 'eval-1', outcome: 'abnormal' }]
    const client = new QueryClient()
    const detail = { ...alert, timeline }
    const page = { items: [alert, { ...alert, id: otherAlertId }], total: 2, limit: 200, offset: 0 }
    const timelinePage = { alerts: [{ ...alert }], truncated: false }
    const badgeList = [{ ...alert }]
    const otherPlant = { items: [{ ...alert }], total: 1, limit: 200, offset: 0 }
    const otherDetail = { ...alert, id: otherAlertId, timeline }

    client.setQueryData(['alerts', alertId], detail)
    client.setQueryData(['plants', plantId, 'alerts', { status: 'all', severity: 'all', limit: 200 }], page)
    client.setQueryData(['plants', plantId, 'alerts', { limit: 200 }], timelinePage)
    client.setQueryData(['plants', plantId, 'alerts', { status: 'open', scope: 'all' }], badgeList)
    client.setQueryData(['plants', otherPlantId, 'alerts', { limit: 200 }], otherPlant)
    client.setQueryData(['alerts', otherAlertId], otherDetail)

    const snapshot = await beginAlertUpdate(client, alertId, plantId, { status: 'acknowledged' })

    expect(client.getQueryData<typeof detail>(['alerts', alertId])).toMatchObject({
      status: 'acknowledged',
      timeline,
    })
    expect(client.getQueryData<typeof page>(['plants', plantId, 'alerts', { status: 'all', severity: 'all', limit: 200 }])?.items[0]?.status).toBe('acknowledged')
    expect(client.getQueryData<typeof page>(['plants', plantId, 'alerts', { status: 'all', severity: 'all', limit: 200 }])?.items[1]?.status).toBe('open')
    expect(client.getQueryData<typeof timelinePage>(['plants', plantId, 'alerts', { limit: 200 }])).toMatchObject({
      truncated: false,
      alerts: [{ status: 'acknowledged' }],
    })
    expect(client.getQueryData<AlertItem[]>(['plants', plantId, 'alerts', { status: 'open', scope: 'all' }])?.[0]?.status).toBe('acknowledged')
    expect(client.getQueryData<typeof otherPlant>(['plants', otherPlantId, 'alerts', { limit: 200 }])?.items[0]?.status).toBe('open')
    expect(client.getQueryData<typeof otherDetail>(['alerts', otherAlertId])?.status).toBe('open')

    restoreAlertCache(client, snapshot)

    expect(client.getQueryData<typeof detail>(['alerts', alertId])).toMatchObject({ status: 'open', timeline })

    writeAlertResult(client, alertId, plantId, {
      ...alert,
      status: 'acknowledged',
      acknowledged_at: '2026-10-22T08:00:00Z',
    })

    expect(client.getQueryData<typeof detail>(['alerts', alertId])).toMatchObject({
      status: 'acknowledged',
      acknowledged_at: '2026-10-22T08:00:00Z',
      timeline,
    })
  })
})
