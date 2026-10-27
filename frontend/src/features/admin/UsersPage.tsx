import { TableSkeleton } from '../../components/Skeletons.tsx'
import {
  Button,
  Checkbox,
  Drawer,
  NativeSelect,
  PasswordInput,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client.ts'
import type { components } from '../../api/schema.d.ts'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { apiErrorMessage, showApiError } from '../../lib/apiError.ts'
import { rolePermissions, type RoleName } from '../auth/matrix.ts'
import { useCurrentUser } from '../auth/useCurrentUser.ts'
import { PageTitle } from '../../components/PageTitle.tsx'

type UserRow = components['schemas']['UserResponse']
type UserCreateRequest = components['schemas']['UserCreateRequest']
type UserUpdateRequest = components['schemas']['UserUpdateRequest']

const roleNames = Object.keys(rolePermissions) as RoleName[]

/** The API refuses these too: the signed-in token would start failing with 403. */
const ownAccountHint = 'You cannot deactivate your own account or change your own role.'

function isRoleName(value: string): value is RoleName {
  return roleNames.some((role) => role === value)
}

type DrawerState = { kind: 'closed' } | { kind: 'create' } | { kind: 'edit'; id: string }

export function UsersPage() {
  const queryClient = useQueryClient()
  const currentUserId = useCurrentUser().data?.id ?? null
  const users = useQuery({
    queryKey: ['users'],
    queryFn: () => api.get<UserRow[]>('/api/v1/users'),
  })
  const [filter, setFilter] = useState('')
  const [drawer, setDrawer] = useState<DrawerState>({ kind: 'closed' })

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['users'] })
  }

  const updateUser = useMutation({
    mutationFn: ({ id, body }: { id: string; body: UserUpdateRequest }) =>
      api.patch<UserRow>(`/api/v1/users/${id}`, body),
    onSuccess: refresh,
    onError: (error) => {
      showApiError(error, 'Could not update the user')
    },
  })

  const rows = users.data ?? []
  const needle = filter.trim().toLowerCase()
  const visible =
    needle === ''
      ? rows
      : rows.filter((account) =>
          [account.username, account.email ?? '', account.role].some((value) => value.toLowerCase().includes(needle)),
        )
  const editing = drawer.kind === 'edit' ? rows.find((account) => account.id === drawer.id) : undefined
  const close = () => setDrawer({ kind: 'closed' })

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Users</PageTitle>
      <div className="aim-toolbar">
        <TextInput
          label="Filter"
          placeholder="Username, email or role"
          value={filter}
          w={240}
          onChange={(event) => setFilter(event.currentTarget.value)}
        />
        <Text className="aim-meta" style={{ alignSelf: 'flex-end' }}>
          {users.data ? `${visible.length} of ${rows.length} accounts` : null}
        </Text>
        <Button className="aim-toolbar-end" onClick={() => setDrawer({ kind: 'create' })}>
          New user
        </Button>
      </div>
      <p className="aim-notice">
        Each account has one role. A role change applies the next time that person signs in. A token already issued
        keeps its previous role until it expires. {ownAccountHint}
      </p>
      <section className="aim-card aim-panel-flush" aria-label="Accounts">
        {users.error != null ? (
          <Text c="red" m={8}>
            {apiErrorMessage(users.error, 'Could not load users')}
          </Text>
        ) : null}
        {users.isPending ? <TableSkeleton label="Loading users" /> : null}
        {users.data ? (
          <div className="aim-table-wrap">
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Username</Table.Th>
                  <Table.Th>Email</Table.Th>
                  <Table.Th>Role</Table.Th>
                  <Table.Th>Active</Table.Th>
                  <Table.Th>Alert emails</Table.Th>
                  <Table.Th>Password</Table.Th>
                  <Table.Th w={64}>
                    <span className="aim-sr-only">Actions</span>
                  </Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {visible.length === 0 ? (
                  <Table.Tr className="aim-empty-row">
                    <Table.Td colSpan={7}>No accounts match the filter</Table.Td>
                  </Table.Tr>
                ) : null}
                {visible.map((account) => {
                  const own = account.id === currentUserId
                  return (
                    <Table.Tr
                      key={account.id}
                      className={
                        drawer.kind === 'edit' && drawer.id === account.id
                          ? 'aim-row-selected'
                          : account.active
                            ? undefined
                            : 'aim-row-muted'
                      }
                    >
                      <Table.Td className="aim-id">{account.username}</Table.Td>
                      <Table.Td>{account.email ?? '—'}</Table.Td>
                      <Table.Td>
                        <OfflineWrite>
                          <NativeSelect
                            size="xs"
                            aria-label={`${account.username} role`}
                            value={account.role}
                            data={[...roleNames]}
                            disabled={own}
                            title={own ? ownAccountHint : undefined}
                            onChange={(event) => {
                              const value = event.currentTarget.value
                              if (isRoleName(value) && value !== account.role) {
                                updateUser.mutate({ id: account.id, body: { role: value } })
                              }
                            }}
                          />
                        </OfflineWrite>
                      </Table.Td>
                      <Table.Td>
                        <OfflineWrite>
                          <Switch
                            size="xs"
                            aria-label={`${account.username} active`}
                            checked={account.active}
                            disabled={own}
                            title={own ? ownAccountHint : undefined}
                            onChange={(event) => {
                              updateUser.mutate({ id: account.id, body: { active: event.currentTarget.checked } })
                            }}
                          />
                        </OfflineWrite>
                      </Table.Td>
                      <Table.Td>
                        <OfflineWrite>
                          <Switch
                            size="xs"
                            aria-label={`${account.username} alert emails`}
                            checked={account.receive_alert_emails}
                            onChange={(event) => {
                              updateUser.mutate({
                                id: account.id,
                                body: { receive_alert_emails: event.currentTarget.checked },
                              })
                            }}
                          />
                        </OfflineWrite>
                      </Table.Td>
                      <Table.Td>{account.must_change_password ? 'Must change' : 'Set'}</Table.Td>
                      <Table.Td>
                        <Button
                          size="compact-xs"
                          variant="default"
                          aria-label={`Edit ${account.username}`}
                          onClick={() => setDrawer({ kind: 'edit', id: account.id })}
                        >
                          Edit
                        </Button>
                      </Table.Td>
                    </Table.Tr>
                  )
                })}
              </Table.Tbody>
            </Table>
          </div>
        ) : null}
      </section>
      <Drawer
        opened={drawer.kind !== 'closed'}
        onClose={close}
        position="right"
        title={drawer.kind === 'create' ? 'New user' : editing ? `Edit ${editing.username}` : 'Edit user'}
      >
        {drawer.kind === 'create' ? <CreateUserForm onDone={close} onCreated={refresh} /> : null}
        {editing ? (
          <EditUserPanel
            account={editing}
            own={editing.id === currentUserId}
            onUpdate={(body) => updateUser.mutate({ id: editing.id, body })}
            onReset={refresh}
          />
        ) : null}
      </Drawer>
    </Stack>
  )
}

function CreateUserForm({ onDone, onCreated }: { readonly onDone: () => void; readonly onCreated: () => Promise<void> }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<RoleName>('Viewer')
  const [receiveAlertEmails, setReceiveAlertEmails] = useState(false)

  const createUser = useMutation({
    mutationFn: (body: UserCreateRequest) => api.post<UserRow>('/api/v1/users', body),
    onSuccess: async () => {
      await onCreated()
      notifications.show({
        color: 'green',
        message: 'User created. They must change the password at the next sign-in.',
      })
      onDone()
    },
    onError: (error) => {
      showApiError(error, 'Could not create the user')
    },
  })

  function handleCreate(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const trimmedEmail = email.trim()
    createUser.mutate({
      username: username.trim(),
      password,
      email: trimmedEmail === '' ? null : trimmedEmail,
      role,
      receive_alert_emails: receiveAlertEmails,
    })
  }

  return (
    <form aria-label="Create user" onSubmit={handleCreate}>
      <Stack gap={8}>
        <p className="aim-form-section">Account</p>
        <TextInput label="Username" required value={username} onChange={(event) => setUsername(event.currentTarget.value)} />
        <PasswordInput
          label="Temporary password"
          description="They must change it at the first sign-in"
          required
          value={password}
          onChange={(event) => setPassword(event.currentTarget.value)}
        />
        <TextInput label="Email" value={email} onChange={(event) => setEmail(event.currentTarget.value)} />
        <p className="aim-form-section">Access</p>
        <NativeSelect
          label="Role"
          value={role}
          data={[...roleNames]}
          onChange={(event) => {
            const value = event.currentTarget.value
            if (isRoleName(value)) {
              setRole(value)
            }
          }}
        />
        <RoleSummary role={role} />
        <Checkbox
          label="Receive alert emails"
          checked={receiveAlertEmails}
          onChange={(event) => setReceiveAlertEmails(event.currentTarget.checked)}
        />
        <div className="aim-form-actions">
          <Button type="button" variant="default" onClick={onDone}>
            Cancel
          </Button>
          <OfflineWrite>
            <Button type="submit" loading={createUser.isPending}>
              Create user
            </Button>
          </OfflineWrite>
        </div>
      </Stack>
    </form>
  )
}

function RoleSummary({ role }: { readonly role: RoleName }) {
  const permissions: readonly string[] = rolePermissions[role]
  return (
    <Text className="aim-meta" size="xs">
      Can: {permissions.map((permission) => permission.replace(/_/g, ' ')).join(', ')}
    </Text>
  )
}

function EditUserPanel({
  account,
  own,
  onUpdate,
  onReset,
}: {
  readonly account: UserRow
  readonly own: boolean
  readonly onUpdate: (body: UserUpdateRequest) => void
  readonly onReset: () => Promise<void>
}) {
  const [temporaryPassword, setTemporaryPassword] = useState('')
  const resetPassword = useMutation({
    mutationFn: (nextPassword: string) =>
      api.post(`/api/v1/users/${account.id}/reset-password`, { password: nextPassword }),
    onSuccess: async () => {
      setTemporaryPassword('')
      await onReset()
      notifications.show({
        color: 'green',
        message: 'Temporary password set. They must change it at the next sign-in.',
      })
    },
    onError: (error) => {
      showApiError(error, 'Could not reset the password')
    },
  })
  const role = isRoleName(account.role) ? account.role : null

  return (
    <Stack gap={8}>
      <p className="aim-form-section">Account</p>
      <div className="aim-kv">
        <span>Username</span>
        <strong>{account.username}</strong>
      </div>
      <div className="aim-kv">
        <span>Password</span>
        <strong>{account.must_change_password ? 'Must change at next sign-in' : 'Set by the user'}</strong>
      </div>
      <div className="aim-kv">
        <span>Email</span>
        <strong>{account.email ?? '—'}</strong>
      </div>
      <p className="aim-form-section">Access</p>
      {own ? <Text size="xs">{ownAccountHint}</Text> : null}
      <OfflineWrite>
        <NativeSelect
          label="Role"
          value={account.role}
          data={[...roleNames]}
          disabled={own}
          onChange={(event) => {
            const value = event.currentTarget.value
            if (isRoleName(value) && value !== account.role) {
              onUpdate({ role: value })
            }
          }}
        />
      </OfflineWrite>
      {role ? <RoleSummary role={role} /> : null}
      <OfflineWrite>
        <Switch
          label="Active"
          checked={account.active}
          disabled={own}
          onChange={(event) => onUpdate({ active: event.currentTarget.checked })}
        />
      </OfflineWrite>
      <OfflineWrite>
        <Switch
          label="Receive alert emails"
          checked={account.receive_alert_emails}
          onChange={(event) => onUpdate({ receive_alert_emails: event.currentTarget.checked })}
        />
      </OfflineWrite>
      <p className="aim-form-section">Password</p>
      <form
        aria-label={`Reset password for ${account.username}`}
        onSubmit={(event) => {
          event.preventDefault()
          if (temporaryPassword.trim() === '') {
            return
          }
          resetPassword.mutate(temporaryPassword)
        }}
      >
        <Stack gap={6}>
          <PasswordInput
            label="Temporary password"
            aria-label={`${account.username} temporary password`}
            value={temporaryPassword}
            onChange={(event) => setTemporaryPassword(event.currentTarget.value)}
          />
          <OfflineWrite>
            <Button type="submit" size="xs" variant="default" loading={resetPassword.isPending}>
              Reset password
            </Button>
          </OfflineWrite>
        </Stack>
      </form>
    </Stack>
  )
}
