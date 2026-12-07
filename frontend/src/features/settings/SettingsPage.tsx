import { LinesSkeleton } from '../../components/Skeletons.tsx'
import { Button, Stack, Text, Textarea, TextInput } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useMutation, useQueryClient, type UseQueryResult } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { postJson, putJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { apiErrorMessage, showApiError } from '../../lib/apiError.ts'
import { canEditConfiguration } from '../auth/permissions.ts'
import { useCurrentUser } from '../auth/useCurrentUser.ts'
import { categoryDescription, categoryTitle, settingHelp, settingLabel, settingUnit } from './catalog.ts'
import {
  useConfigurationCategories,
  type ConfigurationCategory,
  type ConfigurationItem,
} from './queries.ts'
import { formatSettingValue, isJsonSetting, nullableSettingKeys, parseSettingValue } from './values.ts'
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
  const [active, setActive] = useState<string>(categories[0]?.category ?? '')
  const allLoaded = categories.every(({ query }) => query?.data !== undefined)

  useEffect(() => {
    // Deep links such as /settings#settings-economics scroll once every section has its rows.
    const hash = window.location.hash
    if (!allLoaded || !hash.startsWith('#settings-')) {
      return undefined
    }
    const frame = requestAnimationFrame(() => {
      const target = document.getElementById(hash.slice(1))
      if (target !== null && typeof target.scrollIntoView === 'function') {
        target.scrollIntoView({ block: 'start' })
        setActive(hash.slice('#settings-'.length))
      }
    })
    return () => cancelAnimationFrame(frame)
  }, [allLoaded])

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') {
      return undefined
    }
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting)
        const first = visible.sort((left, right) => left.boundingClientRect.top - right.boundingClientRect.top)[0]
        const id = first?.target.getAttribute('data-category')
        if (id) {
          setActive(id)
        }
      },
      { rootMargin: '-80px 0px -60% 0px' },
    )
    for (const element of document.querySelectorAll('[data-category]')) {
      observer.observe(element)
    }
    return () => observer.disconnect()
  }, [])

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Settings</PageTitle>
      <div className="aim-page-intro">
        <p className="aim-page-subtitle">
          Review and update the plant-wide configuration used by monitoring, ingestion, and notifications.
        </p>
      </div>
      <div className="aim-settings">
        <nav className="aim-settings-nav" aria-label="Settings sections">
          <p className="aim-settings-nav-title">Sections</p>
          {categories.map(({ category, query }) => (
            <a
              key={category}
              href={`#settings-${category}`}
              aria-current={active === category ? 'true' : undefined}
              onClick={(event) => {
                event.preventDefault()
                setActive(category)
                document.getElementById(`settings-${category}`)?.scrollIntoView({ block: 'start', behavior: 'smooth' })
              }}
            >
              <span>{categoryTitle(category)}</span>
              <span className="aim-settings-count">{query?.data?.items.length ?? ''}</span>
            </a>
          ))}
          {!editable ? (
            <p className="aim-settings-readonly">
              Read only: your role cannot edit configuration.
            </p>
          ) : null}
        </nav>
        <div className="aim-settings-body">
          {categories.map(({ category, query }) =>
            query === undefined ? null : (
              <CategorySection key={category} category={category} query={query} editable={editable} />
            ),
          )}
        </div>
      </div>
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
  const description = categoryDescription(category)
  const count = query.data?.items.length
  return (
    <section
      className="aim-card aim-panel-flush aim-settings-section"
      id={`settings-${category}`}
      data-category={category}
      data-editable={editable}
      aria-label={categoryTitle(category)}
    >
      <div className="aim-panel-head">
        <div className="aim-panel-head-main">
          <p className="aim-eyebrow">Configuration</p>
          <h2 className="aim-card-title">{categoryTitle(category)}</h2>
          {description !== undefined ? <p className="aim-panel-desc">{description}</p> : null}
        </div>
        <div className="aim-panel-head-actions">
          {count !== undefined ? (
            <span className="aim-count-pill">
              {count} {count === 1 ? 'setting' : 'settings'}
            </span>
          ) : null}
          {editable && category === 'notifications' ? <TestNotificationButton /> : null}
        </div>
      </div>
      {query.error != null ? (
        <Text c="red" m={8} className="aim-inline-error">
          {apiErrorMessage(query.error, `Could not load ${category} settings`)}
        </Text>
      ) : null}
      {query.isPending ? <LinesSkeleton label={`Loading ${categoryTitle(category).toLowerCase()}`} lines={4} /> : null}
      {query.data ? (
        query.data.items.length === 0 ? (
          <Text m={8} className="aim-empty-state">
            No values
          </Text>
        ) : (
          <div className="aim-setting-list">
            <div className="aim-setting-columns" aria-hidden="true">
              <span>Setting</span>
              <span>{editable ? 'Value' : 'Current value'}</span>
              {editable ? <span>Status</span> : null}
            </div>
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
          </div>
        )
      ) : null}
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
      <Button type="button" size="xs" variant="default" onClick={() => send.mutate()} loading={send.isPending}>
        Send test notification
      </Button>
    </OfflineWrite>
  )
}

function SettingMeta({ itemKey, htmlFor }: { readonly itemKey: string; readonly htmlFor?: string }) {
  const label = settingLabel(itemKey)
  const unit = settingUnit(itemKey)
  const help = settingHelp(itemKey)
  return (
    <div className="aim-setting-label">
      <div className="aim-setting-name">
        {htmlFor === undefined ? (
          <Text fw={600} size="sm">
            {label}
          </Text>
        ) : (
          <Text fw={600} size="sm" component="label" htmlFor={htmlFor}>
            {label}
          </Text>
        )}
        {unit !== undefined ? <span className="aim-setting-unit">{unit}</span> : null}
      </div>
      {label !== itemKey ? <code className="aim-setting-key">{itemKey}</code> : null}
      {help !== undefined ? (
        <Text size="xs" c="dimmed" className="aim-setting-help">
          {help}
        </Text>
      ) : null}
    </div>
  )
}

function SettingReadout({ item }: { readonly item: ConfigurationItem }) {
  return (
    <div className="aim-setting-row" role="group" aria-label={item.key}>
      <SettingMeta itemKey={item.key} />
      <div className="aim-setting-value">
        <Text className="aim-mono" size="sm" style={{ whiteSpace: 'pre-wrap' }}>
          {item.value === null && nullableSettingKeys.has(item.key) ? 'Not set' : formatSettingValue(item.value)}
        </Text>
      </div>
    </div>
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
    const nullable = nullableSettingKeys.has(item.key)
    if (draft.trim() === '' && !nullable) {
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

  const dirty = draft !== saved
  return (
    <form className="aim-setting-row aim-setting-editor" aria-label={item.key} onSubmit={handleSubmit}>
      <SettingMeta itemKey={item.key} htmlFor={`setting-${category}-${item.key}`} />
      <div className="aim-setting-control">
        {jsonField ? (
          <Textarea
            id={`setting-${category}-${item.key}`}
            aria-label={item.key}
            value={draft}
            onChange={(event) => {
              setDraft(event.currentTarget.value)
            }}
            minRows={4}
            autosize
            maxRows={10}
            required
            classNames={{ input: 'aim-mono' }}
          />
        ) : (
          <TextInput
            id={`setting-${category}-${item.key}`}
            aria-label={item.key}
            value={draft}
            onChange={(event) => {
              setDraft(event.currentTarget.value)
            }}
            required={!nullableSettingKeys.has(item.key)}
            placeholder={nullableSettingKeys.has(item.key) ? 'Not set' : undefined}
            classNames={{ input: 'aim-mono' }}
          />
        )}
      </div>
      <div className="aim-setting-action">
        <span
          className="aim-setting-state"
          data-dirty={dirty}
          data-pending={save.isPending}
          aria-live="polite"
        >
          {save.isPending ? 'Saving…' : dirty ? 'Unsaved changes' : 'Up to date'}
        </span>
        <OfflineWrite>
          <Button type="submit" size="xs" variant={dirty ? 'filled' : 'default'} loading={save.isPending}>
            Save
          </Button>
        </OfflineWrite>
      </div>
    </form>
  )
}
