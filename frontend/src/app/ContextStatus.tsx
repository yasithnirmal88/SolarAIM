import { StatusMark, cycleMark, sentence } from '../components/StatusMark.tsx'
import { useIsOffline } from './connectivityState.tsx'
import { LiveIndicator } from './LiveIndicator.tsx'
import { usePlantDetail, usePlantReading } from '../features/overview/queries.ts'
import { formatInTimeZone } from '../lib/time.ts'
import { useSelectedPlant } from './selectedPlant.ts'

function clock(iso: string, timeZone: string): string {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(iso))
}

/** Right side of the 28 px context bar: data time, last ingestion, connectivity. */
export function ContextStatus() {
  const { plantId, plant } = useSelectedPlant()
  const detail = usePlantDetail(plantId)
  const reading = usePlantReading(plantId)
  const offline = useIsOffline()
  const timeZone = detail.data?.timezone ?? plant?.timezone ?? 'UTC'
  const observed = reading.data?.observed_at ?? null
  const cycle = detail.data?.last_cycle ?? null
  return (
    <div className="aim-context-status" aria-label="Data status">
      {plant ? <span>{plant.name}</span> : null}
      {observed !== null ? <span>Data as of {formatInTimeZone(observed, timeZone)}</span> : null}
      {cycle !== null ? (
        <StatusMark kind={cycleMark(cycle.status)} size={11}>
          Last ingestion: {sentence(cycle.status)} {clock(cycle.window_start, timeZone)}–{clock(cycle.window_end, timeZone)}
        </StatusMark>
      ) : detail.data !== undefined ? (
        <StatusMark kind="off" size={11}>Last ingestion: none</StatusMark>
      ) : null}
      <span className="aim-context-right">
        <LiveIndicator plantId={plantId} offline={offline} timeZone={timeZone} />
      </span>
    </div>
  )
}
