import { createContext, useContext, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

/** The app shell's 28 px context bar exposes a slot for the page title. */
export const PageTitleSlotContext = createContext<HTMLElement | null>(null)

/**
 * The page's one h1. Inside the app shell it renders into the context bar;
 * rendered alone (tests, change-password) it stays inline.
 */
export function PageTitle({ children }: { readonly children: ReactNode }) {
  const slot = useContext(PageTitleSlotContext)
  const heading = <h1 className="aim-page-title">{children}</h1>
  if (slot === null) {
    return heading
  }
  return createPortal(heading, slot)
}
