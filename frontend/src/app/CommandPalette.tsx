import { useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router'
import { useAlertsByStatus } from '../features/overview/queries.ts'
import { stringShortLabel } from '../features/overview/stringRanking.ts'
import { useInverterStringLists, useInverters } from '../features/strings/queries.ts'
import { searchCommands, type CommandEntry } from './commandSearch.ts'
import type { NavItem } from './navItems.ts'
import { useSelectedPlant } from './selectedPlant.ts'

const SEVERITY_LABEL: Record<string, string> = { high: 'High', medium: 'Medium', low: 'Low' }

/** Entries from data the console already loads: pages, the plant's inverters and strings, open and acknowledged alerts. */
function useCommandEntries(pages: readonly NavItem[]): CommandEntry[] {
  const { plantId } = useSelectedPlant()
  const inverters = useInverters(plantId)
  const inverterList = inverters.data ?? []
  const stringQueries = useInverterStringLists(inverterList.map((inverter) => inverter.id))
  const open = useAlertsByStatus(plantId, 'open')
  const acknowledged = useAlertsByStatus(plantId, 'acknowledged')
  const stringLists = stringQueries.map((query) => query.data)

  {
    const entries: CommandEntry[] = pages.map((page) => ({
      id: `page:${page.to}`,
      group: 'Pages',
      label: page.label,
      to: page.to,
    }))
    const inverterCodes = new Map(inverterList.map((inverter) => [inverter.id, inverter.code]))
    for (const inverter of inverterList) {
      entries.push({
        id: `inverter:${inverter.id}`,
        group: 'Inverters',
        label: inverter.code,
        detail: inverter.name === inverter.code ? undefined : inverter.name,
        to: `/inverters?inverter=${encodeURIComponent(inverter.id)}`,
        keywords: 'inverter heatmap',
      })
    }
    const stringLabels = new Map<string, string>()
    for (const list of stringLists) {
      for (const item of list ?? []) {
        const short = stringShortLabel(item, inverterCodes.get(item.inverter_id))
        stringLabels.set(item.id, short)
        entries.push({
          id: `string:${item.id}`,
          group: 'Strings',
          label: short,
          detail: short === item.code ? undefined : item.code,
          to: `/strings/${encodeURIComponent(item.id)}`,
          keywords: `string ${item.code}`,
        })
      }
    }
    const alerts = [...(open.data?.items ?? []), ...(acknowledged.data?.items ?? [])]
    for (const alert of alerts) {
      const severity = SEVERITY_LABEL[alert.severity] ?? alert.severity
      entries.push({
        id: `alert:${alert.id}`,
        group: 'Alerts',
        label: alert.fingerprint,
        detail: `${severity} · ${alert.status} · ${stringLabels.get(alert.string_id) ?? 'string'}`,
        to: `/alerts/${encodeURIComponent(alert.id)}`,
        keywords: `alert alarm ${alert.severity}`,
      })
    }
    return entries
  }
}

export function CommandPalette({
  pages,
  onClose,
}: {
  readonly pages: readonly NavItem[]
  readonly onClose: () => void
}) {
  const navigate = useNavigate()
  const entries = useCommandEntries(pages)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  // A few hundred entries at most, so filtering on each render is cheap.
  const results = searchCommands(entries, query)
  const activeIndex = Math.min(active, Math.max(0, results.length - 1))

  function go(entry: CommandEntry | undefined) {
    if (entry === undefined) {
      return
    }
    onClose()
    void navigate(entry.to)
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive(results.length === 0 ? 0 : (activeIndex + 1) % results.length)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive(results.length === 0 ? 0 : (activeIndex - 1 + results.length) % results.length)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      go(results[activeIndex])
    } else if (event.key === 'Escape') {
      event.preventDefault()
      onClose()
    }
  }

  return (
    <div
      className="aim-palette-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose()
        }
      }}
    >
      <div className="aim-palette" role="dialog" aria-modal="true" aria-label="Command palette">
        <input
          className="aim-palette-input"
          type="search"
          role="combobox"
          aria-label="Search pages, inverters, strings and alerts"
          aria-expanded="true"
          aria-controls="aim-palette-list"
          aria-activedescendant={results[activeIndex] === undefined ? undefined : `aim-palette-${String(activeIndex)}`}
          placeholder="Search pages, inverters, strings, alerts…"
          autoFocus
          value={query}
          onChange={(event) => {
            setQuery(event.currentTarget.value)
            setActive(0)
          }}
          onKeyDown={onKeyDown}
        />
        <div id="aim-palette-list" className="aim-palette-list" role="listbox" aria-label="Results">
          {results.length === 0 ? <p className="aim-palette-empty">No matches</p> : null}
          {results.map((entry, index) => {
            const heading = index === 0 || results[index - 1]?.group !== entry.group ? entry.group : null
            return (
              <div key={entry.id} role="presentation">
                {heading === null ? null : (
                  <p className="aim-palette-group" role="presentation">
                    {heading}
                  </p>
                )}
                <div
                  id={`aim-palette-${String(index)}`}
                  role="option"
                  aria-selected={index === activeIndex}
                  className="aim-palette-item"
                  onMouseEnter={() => {
                    setActive(index)
                  }}
                  onMouseDown={(event) => {
                    event.preventDefault()
                    go(entry)
                  }}
                >
                  <span className="aim-palette-label">{entry.label}</span>
                  {entry.detail === undefined ? null : <span className="aim-palette-detail">{entry.detail}</span>}
                </div>
              </div>
            )
          })}
        </div>
        <p className="aim-palette-foot">
          <kbd>↑</kbd>
          <kbd>↓</kbd> move · <kbd>Enter</kbd> open · <kbd>Esc</kbd> close
        </p>
      </div>
    </div>
  )
}
