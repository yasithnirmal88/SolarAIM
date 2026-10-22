import { Button, Center, Paper, PasswordInput, Stack, TextInput, Title } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { getAccessToken, setSession } from '../../api/session.ts'
import type { components } from '../../api/schema.d.ts'

type LoginRequest = components['schemas']['LoginRequest']
type TokenResponse = components['schemas']['TokenResponse']

export function LoginPage() {
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (getAccessToken() !== null) {
    return <Navigate to="/" replace />
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault()
    const body: LoginRequest = { username, password }
    setSubmitting(true)
    try {
      const token = await api.post<TokenResponse>('/api/v1/auth/login', body)
      if (token === null) {
        notifications.show({ color: 'red', message: 'Sign in failed' })
        return
      }
      setSession(token.access_token, token.expires_at)
      void navigate('/', { replace: true })
    } catch (error) {
      const message = error instanceof ApiError ? error.message : 'Sign in failed'
      notifications.show({ color: 'red', message })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Center h="100vh">
      <Paper withBorder p="xl" w={360}>
        <form onSubmit={(event) => void handleSubmit(event)}>
          <Stack gap="md">
            <Title order={1}>Sign in</Title>
            <TextInput
              label="Username"
              name="username"
              autoComplete="username"
              required
              value={username}
              onChange={(event) => {
                setUsername(event.currentTarget.value)
              }}
            />
            <PasswordInput
              label="Password"
              name="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => {
                setPassword(event.currentTarget.value)
              }}
            />
            <Button type="submit" loading={submitting}>
              Sign in
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  )
}
