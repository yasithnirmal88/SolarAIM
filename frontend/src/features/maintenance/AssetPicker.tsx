import { Button, SegmentedControl, Select, Text, TextInput } from '@mantine/core'
import { useMemo, useState } from 'react'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { useInverterStringLists, useInverters } from '../strings/queries.ts'
import type { AssetType } from './bodies.ts'

const manualTypes: readonly { value: AssetType; label: string }[] = [
  { value: 'plant', label: 'Plant' },
  { value: 'inverter', label: 'Inverter' },
  { value: 'string', label: 'String' },
  { value: 'panel', label: 'Panel' },
]

function isAssetType(value: string): value is AssetType {
  return manualTypes.some((option) => option.value === value)
}

export interface AssetChoice {
  readonly type: AssetType
  readonly id: string
}

interface Group {
  group: string
  items: { value: string; label: string }[]
}

/** Options for the selected plant: the plant, its inverters, then every string as "INV · PV". */
function useAssetOptions(): { groups: Group[]; loading: boolean } {
  const { plantId, plant } = useSelectedPlant()
  const inverters = useInverters(plantId)
  const inverterList = useMemo(() => inverters.data ?? [], [inverters.data])
  const strings = useInverterStringLists(inverterList.map((inverter) => inverter.id))
  const stringData = strings.map((query) => query.data)
  const groups = (() => {
    const result: Group[] = []
    if (plant) {
      result.push({ group: 'Plant', items: [{ value: `plant:${plant.id}`, label: plant.name }] })
    }
    if (inverterList.length > 0) {
      result.push({
        group: 'Inverters',
        items: inverterList.map((inverter) => ({ value: `inverter:${inverter.id}`, label: inverter.name })),
      })
    }
    const stringItems: Group['items'] = []
    inverterList.forEach((inverter, index) => {
      for (const solarString of stringData[index] ?? []) {
        stringItems.push({
          value: `string:${solarString.id}`,
          label: `${inverter.name} · ${solarString.name} (${solarString.code})`,
        })
      }
    })
    if (stringItems.length > 0) {
      result.push({ group: 'Strings', items: stringItems })
    }
    return result
  })()
  return { groups, loading: inverters.isPending || strings.some((query) => query.isPending) }
}

/**
 * Searchable plant / inverter / string picker for the selected plant. Panels
 * (no list endpoint) and ids pasted from elsewhere use the manual mode.
 */
export function AssetPicker({
  value,
  onChange,
  error,
}: {
  readonly value: AssetChoice | null
  readonly onChange: (next: AssetChoice | null) => void
  readonly error?: string
}) {
  const { groups, loading } = useAssetOptions()
  const known = value !== null && groups.some((group) => group.items.some((item) => item.value === `${value.type}:${value.id}`))
  const [manual, setManual] = useState(value !== null && value.type === 'panel')
  const showManual = manual || (value !== null && !loading && !known)

  if (showManual) {
    return (
      <>
        <div>
          <Text component="label" className="mantine-InputWrapper-label" id="asset-type-label" display="block" mb={2}>
            Asset type
          </Text>
          <SegmentedControl
            aria-labelledby="asset-type-label"
            fullWidth
            value={value?.type ?? 'string'}
            data={[...manualTypes]}
            onChange={(next) => {
              if (isAssetType(next)) {
                onChange({ type: next, id: value?.id ?? '' })
              }
            }}
          />
        </div>
        <TextInput
          label="Asset id"
          description="Paste the id of a panel or any other asset"
          value={value?.id ?? ''}
          onChange={(event) => onChange({ type: value?.type ?? 'string', id: event.currentTarget.value })}
          error={error}
          required
        />
        <Button
          variant="subtle"
          size="compact-xs"
          style={{ alignSelf: 'flex-start' }}
          onClick={() => {
            setManual(false)
            onChange(null)
          }}
        >
          Pick from the plant list instead
        </Button>
      </>
    )
  }

  return (
    <>
      <Select
        label="Asset"
        description="Search the plant, an inverter or a string (e.g. PV12)"
        placeholder={loading ? 'Loading assets…' : 'Search assets'}
        searchable
        clearable
        limit={300}
        maxDropdownHeight={320}
        nothingFoundMessage="No asset matches"
        data={groups}
        value={value === null ? null : `${value.type}:${value.id}`}
        onChange={(next) => {
          if (next === null) {
            onChange(null)
            return
          }
          const [type, id] = next.split(':')
          if (type !== undefined && id !== undefined && isAssetType(type)) {
            onChange({ type, id })
          }
        }}
        error={error}
        required
      />
      <Button
        variant="subtle"
        size="compact-xs"
        style={{ alignSelf: 'flex-start' }}
        onClick={() => setManual(true)}
      >
        Panel or other asset by id
      </Button>
    </>
  )
}
