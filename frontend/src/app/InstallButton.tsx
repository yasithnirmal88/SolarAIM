import { Button } from '@mantine/core'
import { useEffect, useState } from 'react'

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>
}

function isInstalledDisplay(): boolean {
  const standalone = window.navigator as Navigator & { standalone?: boolean }
  return standalone.standalone === true || window.matchMedia('(display-mode: standalone)').matches
}

export function InstallButton() {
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

  if (installed || promptEvent === null) {
    return null
  }

  return (
    <Button
      variant="light"
      onClick={() => {
        const pending = promptEvent
        setPromptEvent(null)
        void pending.prompt()
      }}
    >
      Install
    </Button>
  )
}
