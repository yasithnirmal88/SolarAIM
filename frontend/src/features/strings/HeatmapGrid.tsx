import { Anchor, Badge, Group, Stack, Text, Title, Tooltip } from '@mantine/core'
import { Link } from 'react-router'
import {
  alertBadgeText,
  alertSeverityColor,
  FLAG_BADGE_LABEL,
  FLAG_EXPLANATION,
  heatmapStyle,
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
}

const gridStyle = {
  display: 'grid',
  gridTemplateColumns: 'repeat(auto-fill, minmax(9rem, 1fr))',
  gap: '0.5rem',
} as const

export function HeatmapGrid({ groups, flags, alerts, lowRatio, highRatio }: HeatmapGridProps) {
  return (
    <Stack gap="lg">
      {groups.map((group) => (
        <section key={group.id} aria-label={`${group.name} ${group.code}`}>
          <Title order={2}>{group.name}</Title>
          <Text size="sm" mb="sm">
            {group.code}
          </Text>
          {group.strings.length === 0 ? (
            <Text>No strings</Text>
          ) : (
            <div style={gridStyle}>
              {group.strings.map((string) => (
                <StringCell
                  key={string.id}
                  string={string}
                  flags={flags}
                  alerts={alerts}
                  lowRatio={lowRatio}
                  highRatio={highRatio}
                />
              ))}
            </div>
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
}: {
  readonly string: HeatmapStringModel
  readonly flags: readonly HeatmapFlagModel[]
  readonly alerts: readonly HeatmapAlertModel[]
  readonly lowRatio: number
  readonly highRatio: number
}) {
  const style = heatmapStyle(string.monitored, string.deviationRatio, lowRatio, highRatio)
  const stringFlags = flags.filter((flag) => flag.stringId === string.id)
  const stringAlerts = alerts.filter(
    (alert) =>
      alert.stringId === string.id &&
      (alert.status === 'open' || alert.status === 'acknowledged'),
  )

  return (
    <Anchor
      component={Link}
      to={`/strings/${string.id}`}
      underline="never"
      aria-label={`${string.code}, ${style.label}`}
      data-tone={style.tone}
      data-colour={style.background}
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
      <Text size="xs" c="inherit">
        {cellDetail(string, style.tone, style.label)}
      </Text>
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
  )
}

function cellDetail(string: HeatmapStringModel, tone: HeatmapTone, label: string): string {
  if (tone === 'unmonitored' || tone === 'no-baseline' || string.deviationRatio === null) {
    return label
  }
  return string.deviationRatio.toFixed(2)
}
