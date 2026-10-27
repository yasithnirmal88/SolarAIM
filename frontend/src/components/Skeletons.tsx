/**
 * Skeleton placeholders shown while a panel loads, instead of a blank panel.
 * Each keeps its loading message as screen-reader text, so assistive tech
 * (and tests) still read "Loading …".
 */
function Label({ label }: { readonly label: string }) {
  return <span className="aim-sr-only">{label}</span>
}

export function SkeletonBar({ width = '100%', height = 10 }: { readonly width?: number | string; readonly height?: number }) {
  return <span className="aim-skeleton" style={{ width, height }} aria-hidden="true" />
}

export function LinesSkeleton({ label, lines = 3 }: { readonly label: string; readonly lines?: number }) {
  const widths = ['92%', '76%', '84%', '64%', '88%', '70%']
  return (
    <div className="aim-skeleton-lines" role="status" aria-busy="true">
      <Label label={label} />
      {Array.from({ length: lines }, (_, index) => (
        <SkeletonBar key={index} width={widths[index % widths.length]} />
      ))}
    </div>
  )
}

export function ChartSkeleton({ label, height = 220 }: { readonly label: string; readonly height?: number }) {
  const bars = [18, 26, 40, 58, 72, 86, 80, 64, 46, 30, 20, 12]
  return (
    <div className="aim-skeleton-chart" style={{ height }} role="status" aria-busy="true">
      <Label label={label} />
      {bars.map((bar, index) => (
        <span key={index} className="aim-skeleton" style={{ height: `${String(bar)}%` }} aria-hidden="true" />
      ))}
    </div>
  )
}

export function TableSkeleton({
  label,
  rows = 5,
  columns = 5,
}: {
  readonly label: string
  readonly rows?: number
  readonly columns?: number
}) {
  return (
    <div className="aim-skeleton-table" role="status" aria-busy="true">
      <Label label={label} />
      {Array.from({ length: rows }, (_, row) => (
        <div key={row} className="aim-skeleton-row" style={{ gridTemplateColumns: `repeat(${String(columns)}, minmax(0, 1fr))` }}>
          {Array.from({ length: columns }, (_, column) => (
            <SkeletonBar key={column} width={`${String(55 + ((row * 7 + column * 13) % 40))}%`} />
          ))}
        </div>
      ))}
    </div>
  )
}
