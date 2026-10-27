import { useState, type KeyboardEvent, type MouseEvent } from 'react'
import { Link } from 'react-router'
import { formatInTimeZone } from '../../lib/time.ts'
import {
  formatElectrical,
  formatTally,
  heatmapStyle,
  hasReading,
  heatmapTally,
  HIGH_COLOUR,
  LOW_COLOUR,
  median,
  NORMAL_COLOUR,
  ratioColour,
  type HeatmapAlertModel,
  type HeatmapFlagModel,
  type HeatmapGroupModel,
  type HeatmapStringModel,
} from './heatmap.ts'

export type HeatmapMode = 'category' | 'ratio'

interface HeatmapGridProps {
  readonly groups: readonly HeatmapGroupModel[]
  readonly flags: readonly HeatmapFlagModel[]
  readonly alerts: readonly HeatmapAlertModel[]
  readonly lowRatio: number
  readonly highRatio: number
  readonly timeZone?: string
  readonly inspectedId?: string | null
  readonly onInspect?: (string: HeatmapStringModel) => void
  readonly mode?: HeatmapMode
  readonly deviationsOnly?: boolean
}

const legendItems = [
  { label: 'In range', className: '', style: { background: NORMAL_COLOUR } },
  { label: 'Low', className: '', style: { background: LOW_COLOUR } },
  { label: 'High', className: '', style: { background: HIGH_COLOUR } },
  {
    label: 'No baseline',
    className: '',
    style: { background: 'repeating-linear-gradient(45deg, var(--aim-hatch-a) 0 2px, var(--aim-hatch-b) 2px 4px)' },
  },
  { label: 'No data', className: '', style: { border: '1px solid var(--aim-border-strong)' } },
  { label: 'Not monitored', className: '', style: { border: '1px dashed var(--aim-ink-3)' } },
] as const

export function HeatmapLegend({ mode = 'category' }: { readonly mode?: HeatmapMode }) {
  return (
    <div className="aim-legend-row" aria-label="Heatmap legend">
      {mode === 'ratio' ? (
        <span className="aim-legend-item">
          <span className="aim-mono">0.30</span>
          <span
            className="aim-legend-swatch"
            style={{
              width: 120,
              background: `linear-gradient(90deg, ${ratioColour(0.3)}, ${ratioColour(1)}, ${ratioColour(1.5)})`,
            }}
          />
          <span className="aim-mono">1.50</span>
        </span>
      ) : null}
      {legendItems.map((item) => (
        <span key={item.label} className="aim-legend-item">
          <span className="aim-legend-swatch" style={item.style} />
          {item.label}
        </span>
      ))}
      <span className="aim-legend-item">
        <span className="aim-legend-swatch" style={{ position: 'relative', background: NORMAL_COLOUR }}>
          <span className="aim-cell-alarm" />
        </span>
        Open alarm
      </span>
      <span className="aim-legend-item">
        <span className="aim-legend-swatch" style={{ position: 'relative', background: NORMAL_COLOUR }}>
          <span className="aim-cell-flag" />
        </span>
        Flag
      </span>
    </div>
  )
}

export function readingText(string: HeatmapStringModel, label: string): string {
  const parts = [string.code, label]
  if (string.currentA != null) {
    const expected = string.expectedCurrentA == null ? '' : ` / exp ${formatElectrical(string.expectedCurrentA, 'A')}`
    parts.push(`${formatElectrical(string.currentA, 'A')}${expected}`)
  }
  if (string.deviationRatio != null) {
    parts.push(`ratio ${string.deviationRatio.toFixed(2)}`)
  }
  if (string.voltageV != null) {
    parts.push(formatElectrical(string.voltageV, 'V'))
  }
  return parts.join(' · ')
}

function openAlerts(alerts: readonly HeatmapAlertModel[], stringId: string): HeatmapAlertModel[] {
  return alerts.filter(
    (alert) => alert.stringId === stringId && (alert.status === 'open' || alert.status === 'acknowledged'),
  )
}

function moveFocus(event: KeyboardEvent<HTMLDivElement>) {
  const keys: Record<string, [number, number]> = {
    ArrowLeft: [0, -1],
    ArrowRight: [0, 1],
    ArrowUp: [-1, 0],
    ArrowDown: [1, 0],
  }
  const delta = keys[event.key]
  const target = event.target as HTMLElement
  if (delta === undefined || target.dataset.row === undefined) {
    return
  }
  const row = Number(target.dataset.row) + delta[0]
  const col = Number(target.dataset.col) + delta[1]
  const next = event.currentTarget.querySelector<HTMLElement>(`[data-row="${row}"][data-col="${col}"]`)
  if (next !== null) {
    event.preventDefault()
    next.focus()
  }
}

/**
 * Inverter × string matrix: one row per inverter, one small text-free cell per string.
 * Readings show on hover/focus in the reading line; click selects, Ctrl/⌘-click opens.
 */
export function HeatmapGrid({
  groups,
  flags,
  alerts,
  lowRatio,
  highRatio,
  timeZone = 'UTC',
  inspectedId = null,
  onInspect,
  mode = 'category',
  deviationsOnly = false,
}: HeatmapGridProps) {
  const [hovered, setHovered] = useState<string | null>(null)
  const columns = Math.max(1, ...groups.map((group) => group.strings.length))
  const all = groups.flatMap((group) => group.strings)
  const hoveredString = all.find((string) => string.id === hovered) ?? all.find((string) => string.id === inspectedId)
  const hoveredStyle =
    hoveredString === undefined
      ? null
      : heatmapStyle(hoveredString.monitored, hoveredString.deviationRatio, lowRatio, highRatio, hasReading(hoveredString))
  const hoverFlags = hoveredString === undefined ? [] : flags.filter((flag) => flag.stringId === hoveredString.id)

  return (
    <div>
      <p className="aim-hover-line" aria-live="polite">
        {hoveredString === undefined || hoveredStyle === null
          ? 'Hover or focus a cell to read it. Click to select; Ctrl-click opens the string.'
          : `${readingText(hoveredString, hoveredStyle.label)}${hoverFlags.map((flag) => ` · Flag ${flag.fingerprint}`).join('')}${hoveredString.observedAt == null ? '' : ` · ${formatInTimeZone(hoveredString.observedAt, timeZone)}`}`}
      </p>
      <div
        className="aim-matrix"
        role="group"
        aria-label="String matrix"
        onKeyDown={moveFocus}
        style={{ gridTemplateColumns: `minmax(64px, 120px) repeat(${columns}, minmax(12px, 22px)) 104px` }}
      >
        <span className="aim-matrix-colhead" style={{ textAlign: 'left' }}>
          Inverter
        </span>
        {Array.from({ length: columns }, (_, index) => (
          <span key={index} className="aim-matrix-colhead">
            {columns <= 32 || index % 2 === 0 ? index + 1 : ''}
          </span>
        ))}
        <span className="aim-matrix-colhead" style={{ textAlign: 'right' }}>
          Median · L/H
        </span>
        {groups.map((group, rowIndex) => {
          const tally = heatmapTally(group.strings, lowRatio, highRatio)
          const ratios = group.strings
            .filter((string) => string.monitored && string.deviationRatio !== null)
            .map((string) => string.deviationRatio ?? 0)
          const groupMedian = median(ratios)
          return (
            <div key={group.id} aria-label={`${group.name} ${group.code}`} style={{ display: 'contents' }}>
              <span className="aim-matrix-rowhead" title={group.name}>
                {group.code}
              </span>
              {group.strings.length === 0 ? (
                <span className="aim-meta" style={{ gridColumn: `span ${columns}` }}>
                  No strings
                </span>
              ) : (
                group.strings.map((string, colIndex) => (
                  <StringCell
                    key={string.id}
                    string={string}
                    row={rowIndex}
                    col={colIndex}
                    flags={flags}
                    alerts={alerts}
                    lowRatio={lowRatio}
                    highRatio={highRatio}
                    selected={inspectedId === string.id}
                    mode={mode}
                    deviationsOnly={deviationsOnly}
                    onHover={setHovered}
                    onInspect={onInspect}
                  />
                ))
              )}
              {Array.from({ length: Math.max(0, columns - Math.max(1, group.strings.length)) }, (_, index) => (
                <span key={`pad-${index}`} />
              ))}
              <span
                className="aim-matrix-summary"
                title={formatTally(tally)}
                aria-label={`${group.code} median ${groupMedian === null ? 'none' : groupMedian.toFixed(2)}, low ${tally.low}, high ${tally.high}`}
              >
                {groupMedian === null ? '—' : groupMedian.toFixed(2)} · {tally.low}/{tally.high}
              </span>
            </div>
          )
        })}
      </div>
      <p className="aim-meta" style={{ marginTop: 6 }}>
        {formatTally(heatmapTally(all, lowRatio, highRatio))}
      </p>
    </div>
  )
}

function StringCell({
  string,
  row,
  col,
  flags,
  alerts,
  lowRatio,
  highRatio,
  selected,
  mode,
  deviationsOnly,
  onHover,
  onInspect,
}: {
  readonly string: HeatmapStringModel
  readonly row: number
  readonly col: number
  readonly flags: readonly HeatmapFlagModel[]
  readonly alerts: readonly HeatmapAlertModel[]
  readonly lowRatio: number
  readonly highRatio: number
  readonly selected: boolean
  readonly mode: HeatmapMode
  readonly deviationsOnly: boolean
  readonly onHover: (id: string | null) => void
  readonly onInspect?: (string: HeatmapStringModel) => void
}) {
  const style = heatmapStyle(string.monitored, string.deviationRatio, lowRatio, highRatio, hasReading(string))
  const stringFlags = style.showBadges ? flags.filter((flag) => flag.stringId === string.id) : []
  const stringAlerts = style.showBadges ? openAlerts(alerts, string.id) : []
  const activeAlarm = stringAlerts.some((alert) => alert.recoveredAt === null)
  const dim = deviationsOnly && style.tone !== 'low' && style.tone !== 'high'
  const ratioPaint =
    mode === 'ratio' && string.monitored && string.deviationRatio !== null ? ratioColour(string.deviationRatio) : null
  const classes = ['aim-cell', dim ? 'is-dim' : '', selected ? 'is-selected' : ''].filter(Boolean).join(' ')
  const alarmText = stringAlerts
    .map((alert) => `${alert.recoveredAt === null ? 'Alert' : 'Alert Recovered'} ${alert.severity}`)
    .join(', ')

  const select = (event: MouseEvent<HTMLAnchorElement>) => {
    if (onInspect === undefined || event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) {
      return
    }
    event.preventDefault()
    onInspect(string)
  }

  return (
    <Link
      to={`/strings/${string.id}`}
      aria-label={`${string.code}, ${style.label}`}
      aria-description={[
        string.deviationRatio === null ? null : `ratio ${string.deviationRatio.toFixed(2)}`,
        string.currentA == null ? null : formatElectrical(string.currentA, 'A'),
        ...stringFlags.map((flag) => `Flag ${flag.fingerprint}`),
        alarmText === '' ? null : alarmText,
      ]
        .filter(Boolean)
        .join(', ')}
      aria-current={selected ? 'true' : undefined}
      title={readingText(string, style.label)}
      className={classes}
      data-tone={style.tone}
      data-colour={style.background}
      data-cell-state={style.tone}
      data-flags={stringFlags.map((flag) => flag.fingerprint).join(' ') || undefined}
      data-alerts={alarmText || undefined}
      data-row={row}
      data-col={col}
      tabIndex={row === 0 && col === 0 ? 0 : -1}
      style={ratioPaint === null ? undefined : { background: ratioPaint }}
      onMouseEnter={() => onHover(string.id)}
      onMouseLeave={() => onHover(null)}
      onFocus={() => onHover(string.id)}
      onBlur={() => onHover(null)}
      onClick={select}
      onKeyDown={(event) => {
        if (event.key === ' ' && onInspect !== undefined) {
          event.preventDefault()
          onInspect(string)
        }
      }}
    >
      {activeAlarm ? <span className="aim-cell-alarm" /> : null}
      {stringFlags.length > 0 ? <span className="aim-cell-flag" /> : null}
    </Link>
  )
}
