import { useEffect, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { UnauthorizedPage } from '@/features/auth/UnauthorizedPage'
import { canAccessRoute } from '@/security/permissions/registry'
import { useAegisStore } from '@/stores/aegisStore'

export function RouteGuard({ children }: { children: ReactNode }) {
  const session = useAegisStore((s) => s.session)
  const markSessionExpired = useAegisStore((s) => s.markSessionExpired)
  const location = useLocation()

  useEffect(() => {
    if (!session) return
    const check = () => {
      if (Date.now() > new Date(session.expiresAt).getTime()) {
        markSessionExpired()
      }
    }
    check()
    const id = window.setInterval(check, 15_000)
    return () => window.clearInterval(id)
  }, [session, markSessionExpired])

  if (!session) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />
  }

  if (!canAccessRoute(session.user.role, location.pathname)) {
    return <UnauthorizedPage attemptedPath={location.pathname} />
  }

  return <>{children}</>
}
