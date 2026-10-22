import { useQueryClient } from '@tanstack/react-query'
import { useLayoutEffect } from 'react'
import { useNavigate } from 'react-router'
import { setUnauthorizedHandler } from '../api/client.ts'

export function AuthRedirect() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  useLayoutEffect(() => {
    return setUnauthorizedHandler(() => {
      void navigate('/login', { replace: true })
      queueMicrotask(() => {
        queryClient.clear()
      })
    })
  }, [navigate, queryClient])

  return null
}
