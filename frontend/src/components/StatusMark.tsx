import type { ReactNode } from 'react'

/**
 * Status marker. Every alarm priority uses the same numbered square; only the colour changes:
 * High = red "1", Medium = amber "2" (dark numeral for contrast), Low = blue "3".
 * Flag/diagnostic = slate circle "i". Normal and finished states are a small grey mark.
 * The text label is always rendered next to the shape, so colour is never the only cue.
 */
export type MarkKind = 'p1' | 'p2' | 'p3' | 'diag' | 'ok' | 'off'

const colours = {
  p1: 'var(--aim-p1)',
  p2: 'var(--aim-p2)',
  p3: 'var(--aim-p3)',
  diag: 'var(--aim-diag)',
  muted: 'var(--aim-ink-3)',
} as const

const priority: Partial<Record<MarkKind, { readonly numeral: string; readonly ink: string }>> = {
  p1: { numeral: '1', ink: 'var(--aim-p1-ink)' },
  p2: { numeral: '2', ink: 'var(--aim-p2-ink)' },
  p3: { numeral: '3', ink: 'var(--aim-p3-ink)' },
}

export function MarkShape({ kind, size = 13 }: { readonly kind: MarkKind; readonly size?: number }) {
  const s = size
  const h = s / 2
  const fs = s * 0.72
  let body: ReactNode
  const numbered = priority[kind]
  if (numbered !== undefined) {
    body = (
      <>
        <rect width={s} height={s} rx={Math.max(1.5, s * 0.16)} fill={colours[kind as 'p1' | 'p2' | 'p3']} />
        <text x={h} y={h + fs * 0.36} fontSize={fs} fontWeight={700} fill={numbered.ink} textAnchor="middle">
          {numbered.numeral}
        </text>
      </>
    )
  } else if (kind === 'diag') {
    body = (
      <>
        <circle cx={h} cy={h} r={h} fill={colours.diag} />
        <text x={h} y={h + fs * 0.34} fontSize={fs * 0.9} fontWeight={700} fill="#fff" textAnchor="middle">
          i
        </text>
      </>
    )
  } else if (kind === 'ok') {
    body = <rect x={s * 0.25} y={s * 0.25} width={s * 0.5} height={s * 0.5} fill={colours.muted} />
  } else {
    body = (
      <rect
        x={s * 0.25}
        y={s * 0.25}
        width={s * 0.5}
        height={s * 0.5}
        fill="none"
        stroke={colours.muted}
        strokeWidth={1.2}
      />
    )
  }
  return (
    <svg
      width={s}
      height={s}
      viewBox={`0 0 ${s} ${s}`}
      aria-hidden="true"
      focusable="false"
      style={{ fontFamily: 'var(--aim-font)' }}
    >
      {body}
    </svg>
  )
}

export function StatusMark({
  kind,
  children,
  flashing = false,
  size,
  title,
}: {
  readonly kind: MarkKind
  readonly children?: ReactNode
  readonly flashing?: boolean
  readonly size?: number
  readonly title?: string
}) {
  const muted = kind === 'ok' || kind === 'off'
  const className = ['aim-mark', muted ? 'is-muted' : '', flashing ? 'is-flashing' : ''].filter(Boolean).join(' ')
  return (
    <span className={className} data-mark={kind} title={title}>
      <MarkShape kind={kind} size={size} />
      {children === undefined ? null : <span>{children}</span>}
    </span>
  )
}

export function severityMark(severity: string | null | undefined): MarkKind {
  if (severity === 'high' || severity === 'critical') {
    return 'p1'
  }
  if (severity === 'medium' || severity === 'major') {
    return 'p2'
  }
  if (severity === 'low' || severity === 'minor') {
    return 'p3'
  }
  return 'diag'
}

export function severityLabel(severity: string | null | undefined): string {
  if (severity === 'high') {
    return 'High'
  }
  if (severity === 'medium') {
    return 'Medium'
  }
  if (severity === 'low') {
    return 'Low'
  }
  return severity == null || severity === '' ? 'Other' : sentence(severity)
}

/** `low_current` -> "Low current"; used for fingerprints, statuses and outcomes. */
export function sentence(value: string): string {
  const words = value.replace(/_/g, ' ').trim()
  if (words === '') {
    return value
  }
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** Alarm marker for an alert row: recovered or resolved alarms are grey. */
export function AlertMark({
  severity,
  status,
  recoveredAt,
  withLabel = true,
}: {
  readonly severity: string
  readonly status: string
  readonly recoveredAt: string | null
  readonly withLabel?: boolean
}) {
  const finished = status === 'resolved' || recoveredAt !== null
  const kind = finished ? 'ok' : severityMark(severity)
  const label = severityLabel(severity)
  return (
    <StatusMark kind={kind} flashing={!finished && status === 'open' && kind === 'p1'} title={label}>
      {withLabel ? label : undefined}
    </StatusMark>
  )
}

/** Cycle / ingestion state: succeeded is grey, partial is a medium alarm, failed is high. */
export function cycleMark(status: string): MarkKind {
  if (status === 'failed') {
    return 'p1'
  }
  if (status === 'partial') {
    return 'p2'
  }
  if (status === 'succeeded') {
    return 'ok'
  }
  return 'off'
}
