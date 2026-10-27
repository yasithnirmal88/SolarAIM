import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import '@mantine/core/styles.css'
import '@mantine/notifications/styles.css'
import './styles/console.css'
import { AppProviders } from './app/providers.tsx'
import { AppRouter } from './app/router.tsx'
import { COLOR_SCHEME_STORAGE_KEY } from './app/colorScheme.ts'

// Apply the saved colour scheme before the first paint so dark mode does not flash light.
try {
  const saved = window.localStorage.getItem(COLOR_SCHEME_STORAGE_KEY)
  document.documentElement.setAttribute('data-mantine-color-scheme', saved === 'dark' ? 'dark' : 'light')
} catch {
  // Storage can be unavailable (private mode); Mantine falls back to light.
}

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
