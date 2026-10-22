const PLANT_ID_KEY = 'solaraim.plant_id'

export function readStoredPlantId(): string | null {
  return sessionStorage.getItem(PLANT_ID_KEY)
}

export function storePlantId(plantId: string): void {
  sessionStorage.setItem(PLANT_ID_KEY, plantId)
}

export function clearStoredPlantId(): void {
  sessionStorage.removeItem(PLANT_ID_KEY)
}

export function choosePlantId(plants: readonly { id: string }[], storedId: string | null): string | null {
  if (plants.length === 0) {
    return null
  }
  if (storedId !== null && plants.some((plant) => plant.id === storedId)) {
    return storedId
  }
  const first = plants[0]
  return first === undefined ? null : first.id
}
