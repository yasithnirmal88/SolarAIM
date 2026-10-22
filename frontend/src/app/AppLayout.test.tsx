import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { AppProviders } from './providers.tsx'
import { AppRouter } from './router.tsx'

const navLabels = [
  'Overview',
  'Heatmap',
  'Flags',
  'Alerts',
  'Maintenance',
  'Settings',
  'Ingestion',
] as const

describe('app shell', () => {
  it('renders the navigation labels', () => {
    window.history.pushState({}, '', '/')

    render(
      <AppProviders>
        <AppRouter />
      </AppProviders>,
    )

    for (const label of navLabels) {
      expect(screen.getByRole('link', { name: label })).toBeInTheDocument()
    }
  })
})
