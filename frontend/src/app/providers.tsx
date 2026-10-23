import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { type ReactNode } from 'react'
import { InstallPromptProvider } from './InstallButton.tsx'
import { PlantProvider } from './PlantProvider.tsx'
import { theme } from './theme.ts'

const queryClient = new QueryClient()

interface AppProvidersProps {
  readonly children: ReactNode
}

export function AppProviders({ children }: AppProvidersProps) {
  return (
    <QueryClientProvider client={queryClient}>
      <PlantProvider>
        <MantineProvider theme={theme}>
          <Notifications />
          <InstallPromptProvider>{children}</InstallPromptProvider>
        </MantineProvider>
      </PlantProvider>
    </QueryClientProvider>
  )
}
