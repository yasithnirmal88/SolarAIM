import { LinesSkeleton } from '../components/Skeletons.tsx'
import { Text } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from 'react'
import { ApiError } from '../api/client.ts'
import { getJson } from '../api/json.ts'
import { getAccessToken, subscribeSession } from '../api/session.ts'
import { apiErrorMessage } from '../lib/apiError.ts'
import { choosePlantId, readStoredPlantId, storePlantId } from './plantStorage.ts'
import { SelectedPlantContext, useSelectedPlant, type PlantSummary } from './selectedPlant.ts'

async function fetchPlants(): Promise<PlantSummary[]> {
  const body = await getJson<unknown>('/api/v1/plants')
  if (!Array.isArray(body)) {
    throw new ApiError(500, 'invalid_response', 'Plant list was not an array')
  }
  return body as PlantSummary[]
}

function hasSession(): boolean {
  return getAccessToken() !== null
}

export function PlantProvider({ children }: { readonly children: ReactNode }) {
  // The provider also wraps the login page; asking for plants there only earns a 401.
  const signedIn = useSyncExternalStore(subscribeSession, hasSession, hasSession)
  const plantsQuery = useQuery({
    queryKey: ['plants'],
    queryFn: fetchPlants,
    enabled: signedIn,
  })
  const plants = useMemo(() => plantsQuery.data ?? [], [plantsQuery.data])
  const [chosenId, setChosenId] = useState<string | null>(() => readStoredPlantId())
  const plantId = choosePlantId(plants, chosenId)
  const plant = plants.find((item) => item.id === plantId) ?? null

  useEffect(() => {
    if (plantId !== null && plantId !== readStoredPlantId()) {
      storePlantId(plantId)
    }
  }, [plantId])

  const setPlantId = useCallback((nextId: string) => {
    storePlantId(nextId)
    setChosenId(nextId)
  }, [])

  const value = useMemo(
    () => ({
      plants,
      plant,
      plantId,
      setPlantId,
      isLoading: plantsQuery.isPending,
      error: plantsQuery.error,
    }),
    [plants, plant, plantId, setPlantId, plantsQuery.isPending, plantsQuery.error],
  )

  return <SelectedPlantContext.Provider value={value}>{children}</SelectedPlantContext.Provider>
}

export function PlantStatus() {
  const { plantId, isLoading, error } = useSelectedPlant()
  if (isLoading) {
    return <LinesSkeleton label="Loading plants" />
  }
  if (error != null) {
    return <Text c="red">{apiErrorMessage(error, 'Could not load plants')}</Text>
  }
  if (plantId === null) {
    return <Text>No plant is available.</Text>
  }
  return null
}
