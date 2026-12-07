import { TableSkeleton } from '../../components/Skeletons.tsx'
import { Button, Drawer, Group, NativeSelect, Stack, Table, Text, TextInput, Textarea } from '@mantine/core'
import { AssetPicker, type AssetChoice } from './AssetPicker.tsx'
import { StatusMark } from '../../components/StatusMark.tsx'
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
  const assetIdParam = params.get('asset_id')?.trim() ?? ''
  const assetTypeParam = params.get('asset_type') ?? ''
  const [drawerOpen, setDrawerOpen] = useState(alertId !== null || assetIdParam !== '')
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const [status, setStatus] = useState<MaintenanceStatusFilter>('all')
  const tasks = useMaintenanceList(plantId, status)
  const canManage = useCan('manage_maintenance')

  return (
    <Stack className="aim-page-stack" gap={16}>
      <PageTitle>Maintenance</PageTitle>
      <PlantStatus />
      <section className="aim-card aim-page-controls" aria-label="Maintenance filters">
        <div className="aim-toolbar">
          <NativeSelect
            label="Status"
            value={status}
            data={[...statusOptions]}
            w={160}
            onChange={(event) => {
              const value = event.currentTarget.value
              if (isStatusFilter(value)) {
                setStatus(value)
              }
            }}
          />
          {canManage ? (
            <Button className="aim-toolbar-end" onClick={() => setDrawerOpen(true)}>
              New task
            </Button>
          ) : null}
        </div>
      </section>
      <section className="aim-card aim-panel-flush" aria-label="Maintenance tasks">
        <div className="aim-panel-head">
          <div>
            <h2 className="aim-card-title">Maintenance tasks</h2>
            <p className="aim-card-note" style={{ margin: '2px 0 0' }}>
              Field inspection and repair tasks linked to alerts, strings, inverters, or plant equipment.
            </p>
          </div>
          {tasks.data ? (
            <span className="aim-meta" style={{ margin: 0 }}>
              {tasks.data.items.length} shown
            </span>
          ) : null}
        </div>
        {tasks.error != null ? (
          <Text c="red" m={12}>{apiErrorMessage(tasks.error, 'Could not load maintenance')}</Text>
        ) : null}
        {tasks.data === undefined ? (
          tasks.isPending && plantId !== null ? <TableSkeleton label="Loading maintenance" columns={6} /> : null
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
      {canManage ? (
        <Drawer
          opened={drawerOpen}
          onClose={() => setDrawerOpen(false)}
          title={alertId !== null ? 'Create from alert' : 'Create from asset'}
        >
          <CreateTaskForm
            alertId={alertId}
            plantId={plantId}
            canManage={canManage}
            initialAssetId={assetIdParam}
            initialAssetType={isAssetType(assetTypeParam) ? assetTypeParam : 'string'}
            onClose={() => setDrawerOpen(false)}
          />
        </Drawer>
      ) : null}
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
    return <Text m={8}>No maintenance tasks</Text>
  }
  return (
    <div className="aim-table-wrap">
      {truncated ? <Text m={8}>The maintenance list is truncated.</Text> : null}
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Title</Table.Th>
            <Table.Th>Status</Table.Th>
            <Table.Th>Asset</Table.Th>
            <Table.Th>Alert</Table.Th>
            <Table.Th>Due</Table.Th>
            <Table.Th>Created</Table.Th>
            <Table.Th>Note</Table.Th>
            {canManage ? <Table.Th>Actions</Table.Th> : null}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {tasks.map((task) => (
            <Table.Tr key={task.id}>
              <Table.Td>{task.title}</Table.Td>
              <Table.Td>
                <StatusMark kind={task.status === 'completed' ? 'ok' : task.status === 'in_progress' ? 'ok' : 'off'}>
                  {statusLabel(task.status)}
                </StatusMark>
              </Table.Td>
              <Table.Td>
                <AssetCell task={task} />
              </Table.Td>
              <Table.Td>
                {task.alert_id === null ? (
                  '—'
                ) : (
                  <Link className="aim-id" to={`/alerts/${task.alert_id}`} title={task.alert_id}>
                    {task.alert_id.slice(0, 8)}
                  </Link>
                )}
              </Table.Td>
              <Table.Td className="aim-time">
                <DueCell task={task} timeZone={timeZone} />
              </Table.Td>
              <Table.Td className="aim-time">{formatInTimeZone(task.created_at, timeZone)}</Table.Td>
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
    </div>
  )
}

/** Today's date (yyyy-mm-dd) in the plant's zone. */
function plantToday(timeZone: string): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date())
}

function DueCell({ task, timeZone }: { readonly task: MaintenanceTask; readonly timeZone: string }) {
  const due = task.due_date ?? null
  if (due === null) {
    return <>—</>
  }
  const overdue = task.status !== 'completed' && due < plantToday(timeZone)
  return overdue ? (
    <span className="aim-text-alarm" title="Past the due date">
      {due} · overdue
    </span>
  ) : (
    <>{due}</>
  )
}

function AssetCell({ task }: { readonly task: MaintenanceTask }) {
  const label = `${task.asset_type} ${task.asset_id.slice(0, 8)}`
  if (task.asset_type === 'string') {
    return (
      <Link className="aim-id" to={`/strings/${task.asset_id}`} title={task.asset_id}>
        {label}
      </Link>
    )
  }
  return (
    <span className="aim-id" title={task.asset_id}>
      {label}
    </span>
  )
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
    <Group gap={4} wrap="nowrap" py={2}>
      {task.status === 'open' ? (
        <OfflineWrite>
          <Button type="button" variant="default" loading={start.isPending} onClick={() => start.mutate(task.id)}>
            Start
          </Button>
        </OfflineWrite>
      ) : null}
      <form aria-label={`Complete ${task.title}`} onSubmit={submitComplete} style={{ display: 'flex', gap: 4 }}>
        <TextInput
          aria-label="Completion note"
          placeholder="Completion note"
          value={note}
          onChange={(event) => {
            setNote(event.currentTarget.value)
          }}
          required
          w={160}
        />
        <OfflineWrite>
          <Button type="submit" variant="default" loading={complete.isPending}>
            Complete
          </Button>
        </OfflineWrite>
      </form>
    </Group>
  )
}

function CreateTaskForm({
  alertId,
  plantId,
  canManage,
  initialAssetId = '',
  initialAssetType = 'string',
  onClose,
}: {
  readonly alertId: string | null
  readonly plantId: string | null
  readonly canManage: boolean
  readonly initialAssetId?: string
  readonly initialAssetType?: AssetType
  readonly onClose?: () => void
}) {
  const create = useCreateMaintenance(plantId)
  const [asset, setAsset] = useState<AssetChoice | null>(
    initialAssetId.trim() === '' ? null : { type: initialAssetType, id: initialAssetId.trim() },
  )
  const [dueDate, setDueDate] = useState('')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [assignee, setAssignee] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const fromAlert = alertId !== null

  if (!canManage) {
    return null
  }

  const missingAsset = !fromAlert && (asset === null || asset.id.trim() === '')
  const missingTitle = title.trim() === ''

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    setSubmitted(true)
    const body = maintenanceCreateBody({
      alertId,
      assetType: asset?.type ?? 'string',
      assetId: asset?.id ?? '',
      title,
      description,
      assignee,
      dueDate,
    })
    if (body === null || missingAsset || missingTitle) {
      return
    }
    create.mutate(body, {
      onSuccess: () => {
        setTitle('')
        setDescription('')
        setAssignee('')
        setDueDate('')
        setSubmitted(false)
        if (!fromAlert) {
          setAsset(null)
        }
      },
    })
  }

  return (
    <section aria-label="Create maintenance task">
      <form onSubmit={handleSubmit} noValidate>
        <Stack gap={8}>
          <p className="aim-form-section">Asset</p>
          {fromAlert ? (
            <div className="aim-kv">
              <span>Alert</span>
              <Link className="aim-id" to={`/alerts/${alertId}`}>
                {alertId}
              </Link>
            </div>
          ) : (
            <AssetPicker
              value={asset}
              onChange={setAsset}
              error={submitted && missingAsset ? 'Choose an asset' : undefined}
            />
          )}
          <p className="aim-form-section">Task</p>
          <TextInput
            label="Title"
            value={title}
            onChange={(event) => {
              setTitle(event.currentTarget.value)
            }}
            error={submitted && missingTitle ? 'Enter a title' : undefined}
            required
          />
          <Textarea
            label="Description"
            autosize
            minRows={3}
            value={description}
            onChange={(event) => {
              setDescription(event.currentTarget.value)
            }}
          />
          <Group grow align="flex-start">
            <TextInput
              label="Assignee"
              value={assignee}
              onChange={(event) => {
                setAssignee(event.currentTarget.value)
              }}
            />
            <TextInput
              type="date"
              label="Due date"
              value={dueDate}
              onChange={(event) => {
                setDueDate(event.currentTarget.value)
              }}
            />
          </Group>
          <div className="aim-form-actions">
            {onClose === undefined ? null : (
              <Button type="button" variant="default" onClick={onClose}>
                Cancel
              </Button>
            )}
            <OfflineWrite>
              <Button type="submit" loading={create.isPending} disabled={missingTitle || missingAsset}>
                Create task
              </Button>
            </OfflineWrite>
          </div>
        </Stack>
      </form>
    </section>
  )
}
