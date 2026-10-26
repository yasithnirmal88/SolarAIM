/** IndexedDB keeps this many most recently opened string-detail records. */
export const STRING_DETAIL_BUDGET = 10

export function rememberStringId(current: readonly string[], id: string): string[] {
  if (id === '') {
    return [...current]
  }
  return [id, ...current.filter((item) => item !== id)].slice(0, STRING_DETAIL_BUDGET)
}

/**
 * Queries kept across reloads. Anything else is dropped, including cycles,
 * source health, settings other than detection, users, and alert detail.
 */
export function shouldPersistQuery(
  queryKey: readonly unknown[],
  recentStrings: readonly string[],
  recentInverters: readonly string[],
): boolean {
  if (queryKey.length === 2 && queryKey[0] === 'auth' && queryKey[1] === 'me') {
    return true
  }
  if (queryKey.length === 1 && queryKey[0] === 'plants') {
    return true
  }
  if (queryKey.length === 2 && queryKey[0] === 'configuration' && queryKey[1] === 'detection') {
    return true
  }
  if (queryKey[0] === 'plants' && typeof queryKey[1] === 'string') {
    if (queryKey.length === 2) {
      return true
    }
    const section = queryKey[2]
    if (
      section === 'plant-reading' ||
      section === 'latest' ||
      section === 'inverters' ||
      section === 'flags' ||
      section === 'alerts' ||
      section === 'maintenance'
    ) {
      return true
    }
    return section === 'environment' && queryKey[3] === 'recent'
  }
  if (queryKey[0] === 'inverters' && typeof queryKey[1] === 'string') {
    if (queryKey[2] === 'strings') {
      return true
    }
    return queryKey.length === 2 && recentInverters.includes(queryKey[1])
  }
  if (queryKey[0] === 'strings' && typeof queryKey[1] === 'string') {
    return recentStrings.includes(queryKey[1])
  }
  return false
}
