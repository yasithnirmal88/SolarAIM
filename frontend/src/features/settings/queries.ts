import { useQueries } from '@tanstack/react-query'
import { getJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { configurationCategories } from './catalog.ts'

export type ConfigurationCategory = components['schemas']['ConfigurationCategoryResponse']
export type ConfigurationItem = components['schemas']['ConfigurationItem']

export function useConfigurationCategories() {
  const queries = useQueries({
    queries: configurationCategories.map((category) => ({
      queryKey: ['configuration', category] as const,
      queryFn: () => getJson<ConfigurationCategory>(`/api/v1/configuration/${category}`),
    })),
  })
  return configurationCategories.map((category, index) => ({
    category,
    query: queries[index],
  }))
}
