/** Pure search for the command palette: every query word must appear in an entry's text. */
export type CommandGroup = 'Pages' | 'Inverters' | 'Strings' | 'Alerts'

export interface CommandEntry {
  readonly id: string
  readonly group: CommandGroup
  readonly label: string
  readonly detail?: string
  readonly to: string
  /** Extra words that match but are not shown (codes, ids, severity). */
  readonly keywords?: string
}

export const COMMAND_GROUP_ORDER: readonly CommandGroup[] = ['Pages', 'Inverters', 'Strings', 'Alerts']
export const COMMAND_GROUP_LIMIT = 8

function haystack(entry: CommandEntry): string {
  return `${entry.label} ${entry.detail ?? ''} ${entry.keywords ?? ''}`.toLowerCase()
}

/** Matching entries in group order, at most `limit` per group. An empty query lists pages only. */
export function searchCommands(
  entries: readonly CommandEntry[],
  query: string,
  limit: number = COMMAND_GROUP_LIMIT,
): CommandEntry[] {
  const words = query.toLowerCase().split(/\s+/).filter((word) => word.length > 0)
  const result: CommandEntry[] = []
  for (const group of COMMAND_GROUP_ORDER) {
    if (words.length === 0 && group !== 'Pages') {
      continue
    }
    const matches = entries.filter(
      (entry) => entry.group === group && words.every((word) => haystack(entry).includes(word)),
    )
    if (words.length > 0) {
      // Prefer entries whose label starts with the first word.
      const first = words[0] ?? ''
      matches.sort(
        (left, right) =>
          Number(!left.label.toLowerCase().startsWith(first)) - Number(!right.label.toLowerCase().startsWith(first)),
      )
    }
    result.push(...matches.slice(0, limit))
  }
  return result
}
