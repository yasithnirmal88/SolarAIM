import { TableSkeleton } from '../../components/Skeletons.tsx'
import {
  Button,
  Checkbox,
  NativeSelect,
  PasswordInput,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Title,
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

export function UsersPage() {
  const queryClient = useQueryClient()
  const currentUserId = useCurrentUser().data?.id ?? null
  const users = useQuery({
    queryKey: ['users'],
    queryFn: () => api.get<UserRow[]>('/api/v1/users'),
  })
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<RoleName>('Viewer')
  const [receiveAlertEmails, setReceiveAlertEmails] = useState(false)
  const [temporaryPasswords, setTemporaryPasswords] = useState<Record<string, string>>({})

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['users'] })
  }

  const createUser = useMutation({
    mutationFn: (body: UserCreateRequest) => api.post<UserRow>('/api/v1/users', body),
    onSuccess: async () => {
      setUsername('')
      setPassword('')
      setEmail('')
      setRole('Viewer')
      setReceiveAlertEmails(false)
      await refresh()
      notifications.show({
        color: 'green',
        message: 'User created. They must change the password at the next sign-in.',
      })
    },
    onError: (error) => {
      showApiError(error, 'Could not create the user')
    },
  })

  const updateUser = useMutation({
    mutationFn: ({ id, body }: { id: string; body: UserUpdateRequest }) =>
      api.patch<UserRow>(`/api/v1/users/${id}`, body),
    onSuccess: refresh,
    onError: (error) => {
      showApiError(error, 'Could not update the user')
    },
  })

  const resetPassword = useMutation({
    mutationFn: ({ id, nextPassword }: { id: string; nextPassword: string }) =>
      api.post(`/api/v1/users/${id}/reset-password`, { password: nextPassword }),
    onSuccess: async (_result, variables) => {
      setTemporaryPasswords((current) => ({ ...current, [variables.id]: '' }))
      await refresh()
      notifications.show({
        color: 'green',
        message: 'Temporary password set. They must change it at the next sign-in.',
      })
    },
    onError: (error) => {
      showApiError(error, 'Could not reset the password')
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

  const rows = users.data ?? []

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Users</PageTitle>
      <Text>
        Each account has one role. A role change applies the next time that person signs in. A
        token already issued keeps its previous role until it expires. {ownAccountHint}
      </Text>
      <form className="aim-card" aria-label="Create user" onSubmit={handleCreate}>
        <Stack gap="sm" maw={480}>
          <Title order={2}>Create user</Title>
          <TextInput
            label="Username"
            required
            value={username}
            onChange={(event) => {
              setUsername(event.currentTarget.value)
            }}
          />
          <PasswordInput
            label="Temporary password"
            required
            value={password}
            onChange={(event) => {
              setPassword(event.currentTarget.value)
            }}
          />
          <TextInput
            label="Email"
            value={email}
            onChange={(event) => {
              setEmail(event.currentTarget.value)
            }}
          />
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
          <Checkbox
            label="Receive alert emails"
            checked={receiveAlertEmails}
            onChange={(event) => {
              setReceiveAlertEmails(event.currentTarget.checked)
            }}
          />
          <OfflineWrite>
            <Button type="submit" loading={createUser.isPending}>
              Create user
            </Button>
          </OfflineWrite>
        </Stack>
      </form>
      <section className="aim-card" aria-label="Accounts">
        {users.error != null ? (
          <Text c="red">{apiErrorMessage(users.error, 'Could not load users')}</Text>
        ) : null}
        {users.isPending ? <TableSkeleton label="Loading users" /> : null}
        {users.data ? (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Username</Table.Th>
                <Table.Th>Email</Table.Th>
                <Table.Th>Role</Table.Th>
                <Table.Th>Active</Table.Th>
                <Table.Th>Alert emails</Table.Th>
                <Table.Th>Password</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((account) => (
                <Table.Tr key={account.id}>
                  <Table.Td>
                    {account.username}
                    {account.must_change_password ? <Text size="xs">Must change password</Text> : null}
                  </Table.Td>
                  <Table.Td>{account.email ?? 'none'}</Table.Td>
                  <Table.Td>
                    <OfflineWrite>
                      <NativeSelect
                        aria-label={`${account.username} role`}
                        value={account.role}
                        data={[...roleNames]}
                        disabled={account.id === currentUserId}
                        title={account.id === currentUserId ? ownAccountHint : undefined}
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
                        aria-label={`${account.username} active`}
                        checked={account.active}
                        disabled={account.id === currentUserId}
                        title={account.id === currentUserId ? ownAccountHint : undefined}
                        onChange={(event) => {
                          updateUser.mutate({
                            id: account.id,
                            body: { active: event.currentTarget.checked },
                          })
                        }}
                      />
                    </OfflineWrite>
                  </Table.Td>
                  <Table.Td>
                    <OfflineWrite>
                      <Switch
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
                  <Table.Td>
                    <form
                      aria-label={`Reset password for ${account.username}`}
                      onSubmit={(event) => {
                        event.preventDefault()
                        const nextPassword = temporaryPasswords[account.id] ?? ''
                        if (nextPassword.trim() === '') {
                          return
                        }
                        resetPassword.mutate({ id: account.id, nextPassword })
                      }}
                    >
                      <Stack gap="xs">
                        <PasswordInput
                          aria-label={`${account.username} temporary password`}
                          value={temporaryPasswords[account.id] ?? ''}
                          onChange={(event) => {
                            const value = event.currentTarget.value
                            setTemporaryPasswords((current) => ({ ...current, [account.id]: value }))
                          }}
                        />
                        <OfflineWrite>
                          <Button type="submit" variant="default" size="xs">
                            Reset password
                          </Button>
                        </OfflineWrite>
                      </Stack>
                    </form>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        ) : null}
      </section>
    </Stack>
  )
}
