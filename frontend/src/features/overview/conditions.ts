export function skyLabel(irradianceWPerM2: number | null): string {
  if (irradianceWPerM2 === null) {
    return 'No environment'
  }
  if (irradianceWPerM2 >= 600) {
    return 'Bright'
  }
  if (irradianceWPerM2 >= 200) {
    return 'Moderate'
  }
  return 'Low light'
}

export function lowestStringRatios<T extends { code: string; ratio: number }>(
  items: readonly T[],
  limit = 5,
): T[] {
  return [...items]
    .sort((left, right) => left.ratio - right.ratio || left.code.localeCompare(right.code))
    .slice(0, limit)
}
