let cleaner: () => void = () => undefined

export function setQueryClientCleaner(next: () => void): void {
  cleaner = next
}

export function runQueryClientCleaner(): void {
  cleaner()
}
