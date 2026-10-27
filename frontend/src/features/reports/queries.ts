import { useQuery } from '@tanstack/react-query'
import { getBlob } from '../../api/client.ts'
import { apiPath, getJson } from '../../api/json.ts'
import type { PerformanceReport } from './performance.ts'

export function performancePath(plantId: string, from: string, to: string, suffix = ''): string {
  return apiPath(`/api/v1/plants/${plantId}/performance${suffix}`, { from, to })
}

export function usePerformance(plantId: string | null, from: string, to: string) {
  return useQuery({
    queryKey: ['plants', plantId, 'performance', from, to],
    enabled: plantId !== null,
    staleTime: 5 * 60_000,
    queryFn: () => getJson<PerformanceReport>(performancePath(plantId ?? '', from, to)),
  })
}

/** Fetch the CSV or PDF with the session token and hand it to the browser as a download. */
export async function downloadPerformance(
  plantId: string,
  from: string,
  to: string,
  format: 'csv' | 'pdf',
): Promise<void> {
  const blob = await getBlob(performancePath(plantId, from, to, `/report.${format}`))
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `solaraim-performance-${from}-${to}.${format}`
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
