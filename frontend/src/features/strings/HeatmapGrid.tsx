import { Anchor, Badge, Group, Stack, Text, Tooltip } from '@mantine/core'
import { Link } from 'react-router'
import { formatInTimeZone } from '../../lib/time.ts'
import {
  alertBadgeText,
  alertSeverityColor,
  FLAG_BADGE_LABEL,
  FLAG_EXPLANATION,
  formatElectrical,
  formatTally,
  heatmapStyle,
  heatmapTally,
  HIGH_COLOUR,
  NORMAL_COLOUR,
  NO_BASELINE_COLOUR,
  UNMONITORED_COLOUR,
  type HeatmapAlertModel,
  type HeatmapFlagModel,
  type HeatmapGroupModel,
  type HeatmapStringModel,
  type HeatmapTone,
} from './heatmap.ts'

interface HeatmapGridProps {
  readonly groups: readonly HeatmapGroupModel[]
  readonly flags: readonly HeatmapFlagModel[]
  readonly alerts: readonly HeatmapAlertModel[]
  readonly lowRatio: number
  readonly highRatio: number
  readonly timeZone?: string
  readonly inspectedId?: string | null
  readonly onInspect?: (string: HeatmapStringModel) => void
}

const legendItems = [
  { label: 'Not monitored', colour: UNMONITORED_COLOUR },
  { label: 'No baseline', colour: NO_BASELINE_COLOUR },
  { label: 'In range', colour: NORMAL_COLOUR },
  { label: 'Low', colour: 'hsl(36 92% 68%)', title: 'Colour deepens as the ratio falls' },
  { label: 'High', colour: HIGH_COLOUR },
] as const

export function HeatmapLegend() {
  return (
    <div className="aim-chip-row" aria-label="Heatmap legend">
      {legendItems.map((item) => (
        <span
          key={item.label}
          className="aim-chip"
          title={'title' in item ? item.title : undefined}
          style={{ background: item.colour }}
        >
          {item.label}
        </span>
      ))}
    </div>
  )
}

export function HeatmapGrid({
  groups,
  flags,
  alerts,
  lowRatio,
  highRatio,
  timeZone = 'UTC',
  inspectedId = null,
  onInspect,
}: HeatmapGridProps) {
  return (
    <div className="aim-inverter-board">
      {groups.map((group) => (
        <section key={group.id} aria-label={`${group.name} ${group.code}`}>
          <h2 className="aim-card-title">{group.code}</h2>
          {group.name !== group.code ? <p className="aim-card-note">{group.name}</p> : null}
          {group.strings.length === 0 ? (
            <Text>No strings</Text>
          ) : (
            <>
              <Text size="sm" c="dimmed" mb="sm">
                {formatTally(heatmapTally(group.strings, lowRatio, highRatio))}
              </Text>
              <div className="aim-string-grid">
                {group.strings.map((string) => (
                  <StringCell
                    key={string.id}
                    string={string}
                    flags={flags}
                    alerts={alerts}
                    lowRatio={lowRatio}
                    highRatio={highRatio}
                    timeZone={timeZone}
                    selected={inspectedId === string.id}
                    onInspect={onInspect}
                  />
                ))}
              </div>
            </>
          )}
        </section>
      ))}
    </div>
  )
}

function StringCell({
  string,
  flags,
  alerts,
  lowRatio,
  highRatio,
  timeZone,
  selected,
  onInspect,
}: {
  readonly string: HeatmapStringModel
  readonly flags: readonly HeatmapFlagModel[]
  readonly alerts: readonly HeatmapAlertModel[]
  readonly lowRatio: number
  readonly highRatio: number
  readonly timeZone: string
  readonly selected: boolean
  readonly onInspect?: (string: HeatmapStringModel) => void
}) {
  const style = heatmapStyle(string.monitored, string.deviationRatio, lowRatio, highRatio)
  const stringFlags = flags.filter((flag) => flag.stringId === string.id)
  const stringAlerts = alerts.filter(
    (alert) =>
      alert.stringId === string.id &&
      (alert.status === 'open' || alert.status === 'acknowledged'),
  )
  const lines = cellLines(string, style.tone, style.label)

  return (
    <Tooltip label={<CellTooltip string={string} flags={stringFlags} timeZone={timeZone} />} multiline w={280}>
    <Anchor
      component={Link}
      to={`/strings/${string.id}`}
      underline="never"
      aria-label={`${string.code}, ${style.label}`}
      data-tone={style.tone}
      data-colour={style.background}
      onMouseEnter={() => onInspect?.(string)}
      onFocus={() => onInspect?.(string)}
      className={selected ? 'aim-string-cell is-selected' : 'aim-string-cell'}
      style={{
        background: style.background,
        color: style.color,
        border: style.tone === 'no-baseline' ? '1px dashed #64748b' : '1px solid transparent',
      }}
    >
      <span className="aim-string-code">{string.code}</span>
      {lines.map((line) => (
        <span key={line} className="aim-string-meta">
          {line}
        </span>
      ))}
      {style.showBadges ? (
        <Group gap={4}>
          {stringFlags.map((flag) => (
            <Tooltip
              key={`${flag.stringId}-${flag.fingerprint}`}
              label={`${flag.fingerprint}. ${FLAG_EXPLANATION}`}
              multiline
              w={280}
            >
              <Badge component="span" variant="outline" color="gray" size="xs">
                {FLAG_BADGE_LABEL}
              </Badge>
            </Tooltip>
          ))}
          {stringAlerts.map((alert) => (
            <Badge
              key={alert.id}
              component="span"
              variant="filled"
              color={alertSeverityColor(alert.severity)}
              size="xs"
              aria-label={`${alertBadgeText(alert.recoveredAt)} ${alert.severity}`}
            >
              {alertBadgeText(alert.recoveredAt)}
            </Badge>
          ))}
        </Group>
      ) : null}
    </Anchor>
    </Tooltip>
  )
}

function cellLines(string: HeatmapStringModel, tone: HeatmapTone, label: string): string[] {
  if (tone === 'unmonitored' || tone === 'no-baseline' || string.deviationRatio === null) {
    return ['N/A', label]
  }
  const lines: string[] = []
  if (string.currentA != null) {
    lines.push(formatElectrical(string.currentA, 'A'))
  }
  lines.push(string.deviationRatio.toFixed(2))
  return lines
}

function CellTooltip({
  string,
  flags,
  timeZone,
}: {
  readonly string: HeatmapStringModel
  readonly flags: readonly HeatmapFlagModel[]
  readonly timeZone: string
}) {
  const expected = string.expectedCurrentA == null ? '—' : formatElectrical(string.expectedCurrentA, 'A')
  const voltage = string.voltageV == null ? '—' : formatElectrical(string.voltageV, 'V')
  return (
    <Stack gap={2}>
      <Text size="xs">Expected {expected}</Text>
      <Text size="xs">Voltage {voltage}</Text>
      <Text size="xs">Quality {string.quality ?? '—'}</Text>
      <Text size="xs">
        {string.observedAt == null ? 'No observed time' : formatInTimeZone(string.observedAt, timeZone)}
      </Text>
      {flags.map((flag) => (
        <Text key={flag.fingerprint} size="xs">
          Flag {flag.fingerprint}
        </Text>
      ))}
    </Stack>
  )
}
