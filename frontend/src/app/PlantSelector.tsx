import { NativeSelect } from '@mantine/core'
import { useSelectedPlant } from './selectedPlant.ts'

export function PlantSelector() {
  const { plants, plantId, setPlantId } = useSelectedPlant()
  if (plants.length < 2 || plantId === null) {
    return null
  }
  return (
    <NativeSelect
      label="Plant"
      value={plantId}
      onChange={(event) => {
        setPlantId(event.currentTarget.value)
      }}
      data={plants.map((plant) => ({ value: plant.id, label: plant.name }))}
    />
  )
}
