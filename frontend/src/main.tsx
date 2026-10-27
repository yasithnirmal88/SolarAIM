import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@mantine/core/styles.css'
import '@mantine/notifications/styles.css'
import './styles/console.css'
import { AppProviders } from './app/providers.tsx'
import { AppRouter } from './app/router.tsx'

const root = document.getElementById('root')
if (root === null) {
  throw new Error('Root element #root is missing')
}

createRoot(root).render(
  <StrictMode>
    <AppProviders>
      <AppRouter />
    </AppProviders>
  </StrictMode>,
)
