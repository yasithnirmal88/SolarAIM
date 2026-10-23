import { MantineProvider } from '@mantine/core'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { InstallButton, InstallPromptProvider } from './InstallButton.tsx'

function installPrompt(prompt: () => Promise<void> = () => Promise.resolve()) {
  const event = new Event('beforeinstallprompt', { cancelable: true })
  Object.assign(event, { prompt })
  return event
}

function renderButton() {
  render(
    <MantineProvider>
      <InstallPromptProvider>
        <InstallButton />
      </InstallPromptProvider>
    </MantineProvider>,
  )
}

function setDisplayMode(standalone: boolean) {
  window.matchMedia = (query: string) => ({
    matches: query === '(display-mode: standalone)' ? standalone : false,
    media: query,
    onchange: null,
    addListener: () => undefined,
    removeListener: () => undefined,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    dispatchEvent: () => false,
  })
}

describe('install button', () => {
  afterEach(() => {
    setDisplayMode(false)
  })

  it('stays hidden until the browser offers to install', () => {
    renderButton()

    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()

    act(() => {
      window.dispatchEvent(installPrompt())
    })

    expect(screen.getByRole('button', { name: 'Install' })).toBeInTheDocument()
  })

  it('hides when the app is already installed', () => {
    setDisplayMode(true)
    renderButton()

    act(() => {
      window.dispatchEvent(installPrompt())
    })

    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  })

  it('hides after the app is installed from the button', () => {
    renderButton()

    act(() => {
      window.dispatchEvent(installPrompt())
    })
    expect(screen.getByRole('button', { name: 'Install' })).toBeInTheDocument()

    act(() => {
      window.dispatchEvent(new Event('appinstalled'))
    })

    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  })

  it('shows an offer that arrived before the button mounted', () => {
    function Host({ showButton }: { readonly showButton: boolean }) {
      return (
        <MantineProvider>
          <InstallPromptProvider>
            {showButton ? <InstallButton /> : null}
          </InstallPromptProvider>
        </MantineProvider>
      )
    }

    const view = render(<Host showButton={false} />)

    act(() => {
      window.dispatchEvent(installPrompt())
    })
    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()

    view.rerender(<Host showButton />)
    expect(screen.getByRole('button', { name: 'Install' })).toBeInTheDocument()
  })

  it('calls the deferred install prompt', () => {
    const prompt = vi.fn(() => Promise.resolve())
    renderButton()

    act(() => {
      window.dispatchEvent(installPrompt(prompt))
    })
    fireEvent.click(screen.getByRole('button', { name: 'Install' }))

    expect(prompt).toHaveBeenCalledOnce()
    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  })
})
