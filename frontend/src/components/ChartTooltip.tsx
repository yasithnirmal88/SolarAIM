import type { ReactNode } from 'react'

export interface ChartTooltipRow {
  readonly name: string
  readonly value: string
  readonly colour: string
  readonly dashed?: boolean
}

/** Compact hover readout for Recharts: the exact time and value at the crosshair. */
export function ChartTooltipCard({ title, rows }: { readonly title: ReactNode; readonly rows: readonly ChartTooltipRow[] }) {
  return (
    <div className="aim-chart-tooltip" role="status">
      <p className="aim-chart-tooltip-title">{title}</p>
      {rows.map((row) => (
        <p key={row.name} className="aim-chart-tooltip-row">
          <span
            className={row.dashed ? 'aim-chart-swatch is-dashed' : 'aim-chart-swatch'}
            style={row.dashed ? { borderTopColor: row.colour } : { background: row.colour }}
          />
          <span>{row.name}</span>
          <strong>{row.value}</strong>
        </p>
      ))}
    </div>
  )
}

interface TooltipEntry {
  readonly payload?: unknown
}

/** First payload row of a Recharts tooltip, typed by the caller. */
export function firstPayload<T>(payload: readonly TooltipEntry[] | undefined): T | null {
  const first = payload?.[0]?.payload
  return first === undefined || first === null ? null : (first as T)
}
