import type { ReactNode } from 'react'
import { LogOut } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { VertexMark } from '@/components/shared/VertexMark'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

/**
 * Dedicated distraction-free Student Examination Layout.
 * Intentionally excludes administrative sidebar, global search, Ctrl+K command palette,
 * demo role-switching controls, theme toggles, and unrelated notifications.
 */
export function ExamLayout({ children }: { children: ReactNode }) {
  const session = useAegisStore((s) => s.session)
  const navigate = useNavigate()

  if (!session) return null

  async function handleLogout() {
    await getServices().auth.logout(session)
    navigate('/login', { replace: true })
  }

  return (
    <div
      data-testid="exam-layout"
      className="flex min-h-screen flex-col bg-[var(--aegis-bg-app)] text-[var(--aegis-text-primary)]"
    >
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-4 sm:px-6">
        <div className="flex items-center gap-2.5">
          <VertexMark size={18} />
          <span className="text-sm font-semibold tracking-tight">VerteX</span>
          <span className="hidden text-xs text-[var(--text-muted)] sm:inline">
            Candidate Examination Console
          </span>
          <Badge tone="warning" mono>
            MOCK
          </Badge>
        </div>

        <div className="flex items-center gap-2">
          <span className="hidden font-mono-tech text-xs text-[var(--text-secondary)] sm:inline">
            {session.user.username}
          </span>
          <Button size="xs" variant="ghost" onClick={handleLogout} aria-label="Sign out">
            <LogOut className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Sign Out</span>
          </Button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 p-4 md:p-6">{children}</main>
    </div>
  )
}
