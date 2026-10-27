import { Button } from '@mantine/core'
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>
}

interface InstallPromptValue {
  promptEvent: BeforeInstallPromptEvent | null
  installed: boolean
  clearPrompt: () => void
}

const InstallPromptContext = createContext<InstallPromptValue | null>(null)

function isInstalledDisplay(): boolean {
  const standalone = window.navigator as Navigator & { standalone?: boolean }
  return standalone.standalone === true || window.matchMedia('(display-mode: standalone)').matches
}

export function InstallPromptProvider({ children }: { readonly children: ReactNode }) {
  const [promptEvent, setPromptEvent] = useState<BeforeInstallPromptEvent | null>(null)
  const [installed, setInstalled] = useState(isInstalledDisplay)

  useEffect(() => {
    function onBeforeInstall(event: Event) {
      if (isInstalledDisplay()) {
        return
      }
      event.preventDefault()
      setPromptEvent(event as BeforeInstallPromptEvent)
    }

    function onInstalled() {
      setInstalled(true)
      setPromptEvent(null)
    }

    window.addEventListener('beforeinstallprompt', onBeforeInstall)
    window.addEventListener('appinstalled', onInstalled)
    return () => {
      window.removeEventListener('beforeinstallprompt', onBeforeInstall)
      window.removeEventListener('appinstalled', onInstalled)
    }
  }, [])

  const value = useMemo(
    () => ({
      promptEvent,
      installed,
      clearPrompt: () => setPromptEvent(null),
    }),
    [promptEvent, installed],
  )

  return <InstallPromptContext.Provider value={value}>{children}</InstallPromptContext.Provider>
}

export function InstallButton() {
  const prompt = useContext(InstallPromptContext)
  if (prompt === null) {
    throw new Error('InstallButton must be rendered inside InstallPromptProvider')
  }
  const { promptEvent, installed, clearPrompt } = prompt

  if (installed || promptEvent === null) {
    return null
  }

  return (
    <Button
      className="aim-install"
      variant="white"
      onClick={() => {
        const pending = promptEvent
        clearPrompt()
        void pending.prompt()
      }}
    >
      Install
    </Button>
  )
}
