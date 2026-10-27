import { Anchor, Badge, Group, Stack, Text, Title, Tooltip } from '@mantine/core'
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
  readonly onInspect?: (string: HeatmapStringModel) => void
}

const legendItems = [
  { label: 'Not monitored', colour: UNMONITORED_COLOUR },
  { label: 'No baseline', colour: NO_BASELINE_COLOUR },
  { label: 'Within range', colour: NORMAL_COLOUR },
  {
    label: 'Low (deepens as the ratio falls)',
    colour: 'linear-gradient(90deg, hsl(0 74% 78%), hsl(0 74% 40%))',
  },
  { label: 'High', colour: HIGH_COLOUR },
] as const

export function HeatmapLegend() {
  return (
    <Group aria-label="Heatmap legend" gap="xs" wrap="wrap">
      {legendItems.map((item) => (
        <Group
          key={item.label}
          gap={6}
          wrap="nowrap"
          px="sm"
          py={4}
          style={{ background: '#fff', border: '1px solid #e9ecef', borderRadius: 999 }}
        >
          <span
            aria-hidden
            style={{
              width: 10,
              height: 10,
              borderRadius: 999,
              background: item.colour,
              display: 'inline-block',
              flex: '0 0 auto',
            }}
          />
          <Text size="sm">{item.label}</Text>
        </Group>
      ))}
    </Group>
  )
}

const gridStyle = {
  display: 'grid',
  gridTemplateColumns: 'repeat(auto-fill, minmax(9rem, 1fr))',
  gap: '0.5rem',
} as const

export function HeatmapGrid({
  groups,
  flags,
  alerts,
  lowRatio,
  highRatio,
  timeZone = 'UTC',
  onInspect,
}: HeatmapGridProps) {
  return (
    <Stack gap="lg">
      {groups.map((group) => (
        <section key={group.id} aria-label={`${group.name} ${group.code}`}>
          <Title order={2}>{group.name}</Title>
          <Text size="sm">{group.code}</Text>
          {group.strings.length === 0 ? (
            <Text>No strings</Text>
          ) : (
            <>
              <Text size="sm" mb="sm">
                {formatTally(heatmapTally(group.strings, lowRatio, highRatio))}
              </Text>
              <div style={gridStyle}>
                {group.strings.map((string) => (
                  <StringCell
                    key={string.id}
                    string={string}
                    flags={flags}
                    alerts={alerts}
                    lowRatio={lowRatio}
                    highRatio={highRatio}
                    timeZone={timeZone}
                    onInspect={onInspect}
                  />
                ))}
              </div>
            </>
          )}
        </section>
      ))}
    </Stack>
  )
}

function StringCell({
  string,
  flags,
  alerts,
  lowRatio,
  highRatio,
  timeZone,
  onInspect,
}: {
  readonly string: HeatmapStringModel
  readonly flags: readonly HeatmapFlagModel[]
  readonly alerts: readonly HeatmapAlertModel[]
  readonly lowRatio: number
  readonly highRatio: number
  readonly timeZone: string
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
      style={{
        background: style.background,
        color: style.color,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'flex-start',
        gap: 4,
        minHeight: '5.5rem',
        padding: '0.5rem',
        borderRadius: 8,
        textDecoration: 'none',
        border: style.tone === 'no-baseline' ? '1px dashed #4dabf7' : '1px solid transparent',
      }}
    >
      <Text fw={600} size="sm" c="inherit">
        {string.code}
      </Text>
      {lines.map((line) => (
        <Text key={line} size="xs" c="inherit">
          {line}
        </Text>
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
    return [label]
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
