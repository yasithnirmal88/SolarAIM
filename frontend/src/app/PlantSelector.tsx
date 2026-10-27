import { NativeSelect } from '@mantine/core'
import { useSelectedPlant } from './selectedPlant.ts'

export function PlantSelector() {
  const { plants, plantId, setPlantId } = useSelectedPlant()
  if (plants.length < 2 || plantId === null) {
    return null
  }
  return (
    <NativeSelect
      className="aim-plant"
      label="Plant"
      size="xs"
      styles={{
        label: { color: 'rgba(255,255,255,0.72)' },
        input: {
          background: 'rgba(255,255,255,0.08)',
          color: '#fff',
          borderColor: 'rgba(255,255,255,0.24)',
        },
      }}
      value={plantId}
      onChange={(event) => {
        setPlantId(event.currentTarget.value)
      }}
      data={plants.map((plant) => ({ value: plant.id, label: plant.name }))}
    />
  )
}
