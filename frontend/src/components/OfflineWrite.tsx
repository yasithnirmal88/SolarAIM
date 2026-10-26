import { Tooltip } from '@mantine/core'
import { cloneElement, isValidElement, type ReactElement, type ReactNode } from 'react'
import { useIsOffline } from '../app/connectivityState.tsx'

const OFFLINE_TOOLTIP = 'Unavailable while offline'

export function OfflineWrite({ children }: { readonly children: ReactElement }): ReactNode {
  const offline = useIsOffline()
  if (!offline || !isValidElement(children)) {
    return children
  }
  const disabled = cloneElement(children as ReactElement<{ disabled?: boolean; onClick?: (event: Event) => void }>, {
    disabled: true,
    onClick: (event: Event) => {
      event.preventDefault()
      event.stopPropagation()
    },
  })
  return (
    <Tooltip label={OFFLINE_TOOLTIP}>
      <span title={OFFLINE_TOOLTIP} style={{ display: 'inline-block' }}>
        {disabled}
      </span>
    </Tooltip>
  )
}
