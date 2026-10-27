import { LinesSkeleton } from '../../components/Skeletons.tsx'
import { Button, Stack, Text, Textarea, TextInput, Title } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useMutation, useQueryClient, type UseQueryResult } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { postJson, putJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { apiErrorMessage, showApiError } from '../../lib/apiError.ts'
import { canEditConfiguration } from '../auth/permissions.ts'
import { useCurrentUser } from '../auth/useCurrentUser.ts'
import { categoryTitle, settingHelp } from './catalog.ts'
import {
  useConfigurationCategories,
  type ConfigurationCategory,
  type ConfigurationItem,
} from './queries.ts'
import { formatSettingValue, isJsonSetting, parseSettingValue } from './values.ts'
import { PageTitle } from '../../components/PageTitle.tsx'

type ConfigurationUpdate = components['schemas']['ConfigurationItem']
type TestNotificationResponse = components['schemas']['TestNotificationResponse']

function notifyFailure(error: unknown, fallback: string): void {
  showApiError(error, fallback)
}

export function SettingsPage() {
  const user = useCurrentUser()
  const editable = user.data !== undefined && canEditConfiguration(user.data)
  const categories = useConfigurationCategories()

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Settings</PageTitle>
      {categories.map(({ category, query }) =>
        query === undefined ? null : (
          <CategorySection key={category} category={category} query={query} editable={editable} />
        ),
      )}
    </Stack>
  )
}

function CategorySection({
  category,
  query,
  editable,
}: {
  readonly category: string
  readonly query: UseQueryResult<ConfigurationCategory>
  readonly editable: boolean
}) {
  return (
    <section className="aim-card" aria-label={categoryTitle(category)}>
      <Title order={2}>{categoryTitle(category)}</Title>
      {query.error != null ? (
        <Text c="red">{apiErrorMessage(query.error, `Could not load ${category} settings`)}</Text>
      ) : null}
      {query.isPending ? <LinesSkeleton label={`Loading ${categoryTitle(category).toLowerCase()}`} lines={4} /> : null}
      {query.data ? (
        query.data.items.length === 0 ? (
          <Text>No values</Text>
        ) : (
          <Stack gap="md" mt="sm">
            {query.data.items.map((item) =>
              editable ? (
                <SettingEditor
                  key={`${category}:${item.key}:${formatSettingValue(item.value)}`}
                  category={category}
                  item={item}
                />
              ) : (
                <SettingReadout key={`${category}:${item.key}`} item={item} />
              ),
            )}
          </Stack>
        )
      ) : null}
      {editable && category === 'notifications' ? <TestNotificationButton /> : null}
    </section>
  )
}

function TestNotificationButton() {
  const send = useMutation({
    mutationFn: () => postJson<TestNotificationResponse>('/api/v1/operations/test-notification'),
    onSuccess: (body) => {
      const failed = body.results.filter((result) => result.status === 'failed')
      if (failed.length === 0) {
        notifications.show({ color: 'green', message: 'Test notification sent' })
        return
      }
      const detail = failed
        .map((result) => result.error ?? result.recipient)
        .filter((text) => text !== '')
        .join('; ')
      notifications.show({
        color: 'red',
        message: detail === '' ? 'Test notification failed' : detail,
      })
    },
    onError: (error) => {
      notifyFailure(error, 'Could not send the test notification')
    },
  })

  return (
    <OfflineWrite>
      <Button type="button" mt="md" onClick={() => send.mutate()} loading={send.isPending}>
        Send test notification
      </Button>
    </OfflineWrite>
  )
}

function SettingReadout({ item }: { readonly item: ConfigurationItem }) {
  const help = settingHelp(item.key)
  return (
    <Stack gap={2} role="group" aria-label={item.key}>
      <Text fw={600}>{item.key}</Text>
      {help !== undefined ? (
        <Text size="sm" c="dimmed">
          {help}
        </Text>
      ) : null}
      <Text style={{ whiteSpace: 'pre-wrap' }}>{formatSettingValue(item.value)}</Text>
    </Stack>
  )
}

function SettingEditor({
  category,
  item,
}: {
  readonly category: string
  readonly item: ConfigurationItem
}) {
  const saved = formatSettingValue(item.value)
  const [draft, setDraft] = useState(saved)
  const queryClient = useQueryClient()
  const help = settingHelp(item.key)
  const jsonField = isJsonSetting(item.key, saved)
  const save = useMutation({
    mutationFn: (value: unknown) => {
      const body: { value: unknown } = { value }
      return putJson<ConfigurationUpdate>(
        `/api/v1/configuration/${encodeURIComponent(category)}/${encodeURIComponent(item.key)}`,
        body,
      )
    },
    onSuccess: (updated) => {
      queryClient.setQueryData<ConfigurationCategory>(['configuration', category], (current) => {
        if (current === undefined) {
          return current
        }
        return {
          ...current,
          items: current.items.map((entry) => (entry.key === updated.key ? updated : entry)),
        }
      })
    },
    onError: (error) => {
      setDraft(saved)
      notifyFailure(error, 'Could not save the setting')
    },
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    if (draft.trim() === '') {
      return
    }
    let value: unknown
    try {
      value = parseSettingValue(item.key, draft)
    } catch (error) {
      notifyFailure(error, 'Could not save the setting')
      return
    }
    save.mutate(value)
  }

  return (
    <form aria-label={item.key} onSubmit={handleSubmit}>
      <Stack gap="xs" maw={520}>
        {jsonField ? (
          <Textarea
            label={item.key}
            description={help}
            value={draft}
            onChange={(event) => {
              setDraft(event.currentTarget.value)
            }}
            minRows={4}
            required
          />
        ) : (
          <TextInput
            label={item.key}
            description={help}
            value={draft}
            onChange={(event) => {
              setDraft(event.currentTarget.value)
            }}
            required
          />
        )}
        <OfflineWrite>
          <Button type="submit" loading={save.isPending}>
            Save
          </Button>
        </OfflineWrite>
      </Stack>
    </form>
  )
}
