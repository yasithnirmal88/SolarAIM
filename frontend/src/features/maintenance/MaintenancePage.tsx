import { Anchor, Button, Group, NativeSelect, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { useCan } from '../auth/permissions.ts'
import { maintenanceCreateBody, type AssetType } from './bodies.ts'
import {
  useCompleteMaintenance,
  useCreateMaintenance,
  useMaintenanceList,
  useStartMaintenance,
  type MaintenanceStatusFilter,
  type MaintenanceTask,
} from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'

const statusOptions: readonly { value: MaintenanceStatusFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In progress' },
  { value: 'completed', label: 'Completed' },
]

const assetTypeOptions: readonly { value: AssetType; label: string }[] = [
  { value: 'plant', label: 'Plant' },
  { value: 'inverter', label: 'Inverter' },
  { value: 'string', label: 'String' },
  { value: 'panel', label: 'Panel' },
]

function isStatusFilter(value: string): value is MaintenanceStatusFilter {
  return statusOptions.some((option) => option.value === value)
}

function isAssetType(value: string): value is AssetType {
  return assetTypeOptions.some((option) => option.value === value)
}

function statusLabel(status: string): string {
  const match = statusOptions.find((option) => option.value === status)
  return match === undefined ? status : match.label
}

export function MaintenancePage() {
  const [params] = useSearchParams()
  const alertIdParam = params.get('alert_id')
  const alertId = alertIdParam === null || alertIdParam.trim() === '' ? null : alertIdParam.trim()
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const [status, setStatus] = useState<MaintenanceStatusFilter>('all')
  const tasks = useMaintenanceList(plantId, status)
  const canManage = useCan('manage_maintenance')

  return (
    <Stack className="aim-page-stack" gap="lg">
      <PageTitle>Maintenance</PageTitle>
      <PlantStatus />
      <NativeSelect
        label="Status"
        value={status}
        data={[...statusOptions]}
        onChange={(event) => {
          const value = event.currentTarget.value
          if (isStatusFilter(value)) {
            setStatus(value)
          }
        }}
      />
      <section className="aim-card" aria-label="Maintenance tasks">
        {tasks.error != null ? (
          <Text c="red">{apiErrorMessage(tasks.error, 'Could not load maintenance')}</Text>
        ) : null}
        {tasks.data === undefined ? (
          tasks.isPending && plantId !== null ? <Text>Loading maintenance</Text> : null
        ) : (
          <TaskTable
            tasks={tasks.data.items}
            truncated={tasks.data.total > tasks.data.items.length}
            timeZone={timeZone}
            plantId={plantId}
            canManage={canManage}
          />
        )}
      </section>
      <CreateTaskForm alertId={alertId} plantId={plantId} canManage={canManage} />
    </Stack>
  )
}

function TaskTable({
  tasks,
  truncated,
  timeZone,
  plantId,
  canManage,
}: {
  readonly tasks: readonly MaintenanceTask[]
  readonly truncated: boolean
  readonly timeZone: string
  readonly plantId: string | null
  readonly canManage: boolean
}) {
  if (tasks.length === 0) {
    return <Text>No maintenance tasks</Text>
  }
  return (
    <Stack gap="sm">
      {truncated ? <Text>The maintenance list is truncated.</Text> : null}
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Title</Table.Th>
            <Table.Th>Status</Table.Th>
            <Table.Th>Asset</Table.Th>
            <Table.Th>Alert</Table.Th>
            <Table.Th>Created</Table.Th>
            <Table.Th>Note</Table.Th>
            {canManage ? <Table.Th>Actions</Table.Th> : null}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {tasks.map((task) => (
            <Table.Tr key={task.id}>
              <Table.Td>{task.title}</Table.Td>
              <Table.Td>{statusLabel(task.status)}</Table.Td>
              <Table.Td>
                <AssetCell task={task} />
              </Table.Td>
              <Table.Td>
                {task.alert_id === null ? (
                  '—'
                ) : (
                  <Anchor component={Link} to={`/alerts/${task.alert_id}`}>
                    {task.alert_id}
                  </Anchor>
                )}
              </Table.Td>
              <Table.Td>{formatInTimeZone(task.created_at, timeZone)}</Table.Td>
              <Table.Td>{task.completion_note ?? '—'}</Table.Td>
              {canManage ? (
                <Table.Td>
                  {task.status === 'completed' ? (
                    '—'
                  ) : (
                    <TaskActions task={task} plantId={plantId} />
                  )}
                </Table.Td>
              ) : null}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  )
}

function AssetCell({ task }: { readonly task: MaintenanceTask }) {
  const label = `${task.asset_type} ${task.asset_id}`
  if (task.asset_type === 'string') {
    return (
      <Anchor component={Link} to={`/strings/${task.asset_id}`}>
        {label}
      </Anchor>
    )
  }
  return label
}

function TaskActions({ task, plantId }: { readonly task: MaintenanceTask; readonly plantId: string | null }) {
  const start = useStartMaintenance(plantId)
  const complete = useCompleteMaintenance(plantId)
  const [note, setNote] = useState('')

  function submitComplete(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const trimmed = note.trim()
    if (trimmed === '') {
      return
    }
    complete.mutate({ taskId: task.id, note: trimmed })
  }

  return (
    <Stack gap="xs">
      {task.status === 'open' ? (
        <OfflineWrite>
          <Button type="button" loading={start.isPending} onClick={() => start.mutate(task.id)}>
            Start
          </Button>
        </OfflineWrite>
      ) : null}
      <form aria-label={`Complete ${task.title}`} onSubmit={submitComplete}>
        <Stack gap="xs">
          <TextInput
            label="Completion note"
            value={note}
            onChange={(event) => {
              setNote(event.currentTarget.value)
            }}
            required
          />
          <OfflineWrite>
            <Button type="submit" loading={complete.isPending}>
              Complete
            </Button>
          </OfflineWrite>
        </Stack>
      </form>
    </Stack>
  )
}

function CreateTaskForm({
  alertId,
  plantId,
  canManage,
}: {
  readonly alertId: string | null
  readonly plantId: string | null
  readonly canManage: boolean
}) {
  const create = useCreateMaintenance(plantId)
  const [assetType, setAssetType] = useState<AssetType>('string')
  const [assetId, setAssetId] = useState('')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [assignee, setAssignee] = useState('')
  const fromAlert = alertId !== null

  if (!canManage) {
    return null
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const body = maintenanceCreateBody({
      alertId,
      assetType,
      assetId,
      title,
      description,
      assignee,
    })
    if (body === null) {
      return
    }
    create.mutate(body, {
      onSuccess: () => {
        setTitle('')
        setDescription('')
        setAssignee('')
        if (!fromAlert) {
          setAssetId('')
        }
      },
    })
  }

  const missingAsset = !fromAlert && assetId.trim() === ''

  return (
    <section className="aim-card" aria-label="Create maintenance task">
      <Title order={2}>{fromAlert ? 'Create from alert' : 'Create from asset'}</Title>
      {fromAlert ? (
        <Text mb="sm">
          Alert{' '}
          <Anchor component={Link} to={`/alerts/${alertId}`}>
            {alertId}
          </Anchor>
        </Text>
      ) : null}
      <form onSubmit={handleSubmit}>
        <Stack gap="sm" maw={480}>
          {fromAlert ? null : (
            <Group align="end">
              <NativeSelect
                label="Asset type"
                value={assetType}
                data={[...assetTypeOptions]}
                onChange={(event) => {
                  const value = event.currentTarget.value
                  if (isAssetType(value)) {
                    setAssetType(value)
                  }
                }}
              />
              <TextInput
                label="Asset id"
                value={assetId}
                onChange={(event) => {
                  setAssetId(event.currentTarget.value)
                }}
                required
                style={{ flex: 1 }}
              />
            </Group>
          )}
          <TextInput
            label="Title"
            value={title}
            onChange={(event) => {
              setTitle(event.currentTarget.value)
            }}
            required
          />
          <TextInput
            label="Description"
            value={description}
            onChange={(event) => {
              setDescription(event.currentTarget.value)
            }}
          />
          <TextInput
            label="Assignee"
            value={assignee}
            onChange={(event) => {
              setAssignee(event.currentTarget.value)
            }}
          />
          <OfflineWrite>
            <Button type="submit" loading={create.isPending} disabled={title.trim() === '' || missingAsset}>
              Create task
            </Button>
          </OfflineWrite>
        </Stack>
      </form>
    </section>
  )
}
