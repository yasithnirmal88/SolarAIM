import { Alert } from '@mantine/core'
import { useSelectedPlant } from './selectedPlant.ts'
import { useIsOffline, useLastFetchAt } from './connectivityState.tsx'
import { formatClockInTimeZone } from '../lib/time.ts'

export function offlineBannerText(lastFetchAt: string | null, timeZone: string): string {
  if (lastFetchAt === null) {
    return 'Offline - showing data from --:--'
  }
  return `Offline - showing data from ${formatClockInTimeZone(new Date(lastFetchAt), timeZone)}`
}

export function OfflineBanner() {
  const offline = useIsOffline()
  const lastFetchAt = useLastFetchAt()
  const { plant } = useSelectedPlant()
  if (!offline) {
    return null
  }
  return (
    <Alert className="aim-offline" color="orange" role="status" mb="md">
      {offlineBannerText(lastFetchAt, plant?.timezone ?? 'UTC')}
    </Alert>
  )
}
