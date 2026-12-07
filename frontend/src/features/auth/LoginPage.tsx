import { Button, PasswordInput, Stack, TextInput } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { ApiError, api } from '../../api/client.ts'
import { getAccessToken, setSession } from '../../api/session.ts'
import type { components } from '../../api/schema.d.ts'
import { SolarLogo } from '../../app/icons.tsx'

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
    <div className="aim-login">
      <div className="aim-login-card">
        <div className="aim-login-head">
          <span className="aim-login-logo">
            <SolarLogo size={36} />
          </span>
          <div>
            <div className="aim-login-brand">SolarAIM</div>
            <p className="aim-login-sub">Plant monitoring console</p>
          </div>
        </div>
        <form className="aim-login-form" onSubmit={(event) => void handleSubmit(event)}>
          <Stack gap={12}>
            <div className="aim-login-heading">
              <h1>Sign in</h1>
              <p className="aim-login-hint">Use your SolarAIM account to continue to the console.</p>
            </div>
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
            <Button type="submit" loading={submitting} fullWidth>
              Sign in
            </Button>
          </Stack>
        </form>
        <p className="aim-login-foot">SolarAIM console · version {String(import.meta.env.VITE_APP_VERSION ?? 'dev')}</p>
      </div>
    </div>
  )
}
