import { Button, PasswordInput, Stack, Text, Title } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api } from '../../api/client.ts'
import { SolarLogo } from '../../app/icons.tsx'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { apiErrorMessage } from '../../lib/apiError.ts'

export function ChangePasswordPage() {
  const queryClient = useQueryClient()
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault()
    setSubmitting(true)
    try {
      await api.post('/api/v1/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      })
      setCurrentPassword('')
      setNewPassword('')
      await queryClient.invalidateQueries()
      notifications.show({ color: 'green', message: 'Password changed' })
    } catch (error) {
      notifications.show({
        color: 'red',
        message: apiErrorMessage(error, 'Could not change the password'),
      })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Stack className="aim-card aim-change-password" gap="md" maw={520}>
      <div className="aim-change-head">
        <span className="aim-change-logo">
          <SolarLogo size={32} />
        </span>
        <div>
          <p className="aim-eyebrow">Account security</p>
          <Title className="aim-page-title" order={1}>Change password</Title>
        </div>
      </div>
      <Text className="aim-change-note">
        This account has a temporary password. Choose a new one before using SolarAIM. A wrong
        current password does not sign you out.
      </Text>
      <form aria-label="Change password" onSubmit={(event) => void handleSubmit(event)}>
        <Stack gap="sm">
          <PasswordInput
            label="Current password"
            name="current-password"
            autoComplete="current-password"
            required
            value={currentPassword}
            onChange={(event) => {
              setCurrentPassword(event.currentTarget.value)
            }}
          />
          <PasswordInput
            label="New password"
            name="new-password"
            autoComplete="new-password"
            required
            value={newPassword}
            onChange={(event) => {
              setNewPassword(event.currentTarget.value)
            }}
          />
          <OfflineWrite>
            <Button type="submit" loading={submitting}>
              Change password
            </Button>
          </OfflineWrite>
        </Stack>
      </form>
    </Stack>
  )
}
