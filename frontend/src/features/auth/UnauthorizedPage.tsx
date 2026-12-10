import { ShieldX } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { Card, CardContent } from '@/components/ui/Card'
import { getLandingRoute, ROLE_REGISTRY } from '@/security/permissions/registry'
import { useAegisStore } from '@/stores/aegisStore'

export function UnauthorizedPage({ attemptedPath }: { attemptedPath?: string }) {
  const session = useAegisStore((s) => s.session)
  const navigate = useNavigate()
  const roleDef = session ? ROLE_REGISTRY[session.user.role] : null

  return (
    <div className="flex min-h-[70vh] items-center justify-center p-6">
      <Card className="max-w-lg border-[#EF4444]/40">
        <CardContent className="space-y-4 p-6">
          <div className="flex items-center gap-3">
            <div className="rounded-[6px] border border-[#EF4444]/30 bg-[#EF4444]/10 p-2.5 text-[#EF4444]">
              <ShieldX className="h-5 w-5" />
            </div>
            <div>
              <h1 className="font-display text-lg font-semibold text-[var(--aegis-text-primary)]">
                Access Denied — Least-Privilege Boundary
              </h1>
              <p className="text-xs text-[var(--aegis-text-secondary)]">
                HTTP 403 Equivalent · Client-side demonstration guard
              </p>
            </div>
          </div>

          <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 text-xs space-y-1">
            <p className="text-[var(--aegis-text-secondary)]">
              Authenticated role:{' '}
              <span className="font-semibold text-[var(--aegis-text-primary)]">
                {roleDef?.label ?? 'Unauthenticated'}
              </span>
            </p>
            {attemptedPath && (
              <p className="text-[var(--aegis-text-secondary)]">
                Attempted route:{' '}
                <code className="font-mono-tech text-[#F87171]">{attemptedPath}</code>
              </p>
            )}
            {roleDef && (
              <p className="text-[var(--aegis-text-muted)]">Scope: {roleDef.scopeNote}</p>
            )}
          </div>

          <div className="flex items-center justify-end gap-2">
            <Button
              variant="primary"
              size="sm"
              onClick={() => navigate(session ? getLandingRoute(session.user.role) : '/login')}
            >
              Return to Authorized Workspace
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
