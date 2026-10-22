import { createContext, useContext } from 'react'
import type { components } from '../api/schema.d.ts'

export type PlantSummary = components['schemas']['PlantResponse']

export interface SelectedPlant {
  plants: PlantSummary[]
  plant: PlantSummary | null
  plantId: string | null
  setPlantId: (plantId: string) => void
  isLoading: boolean
  error: unknown
}

export const SelectedPlantContext = createContext<SelectedPlant | null>(null)

export function useSelectedPlant(): SelectedPlant {
  const value = useContext(SelectedPlantContext)
  if (value === null) {
    throw new Error('useSelectedPlant must be used within PlantProvider')
  }
  return value
}
