import type { ReactNode } from 'react'
import { LogOut, Moon, Shield, Sun } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

/**
 * Dedicated distraction-free Student Examination Layout.
 * Intentionally excludes administrative sidebar, global search, Ctrl+K command palette,
 * demo role-switching controls, and unrelated notifications.
 */
export function ExamLayout({ children }: { children: ReactNode }) {
  const session = useAegisStore((s) => s.session)
  const theme = useAegisStore((s) => s.theme)
  const setTheme = useAegisStore((s) => s.setTheme)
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
          <Shield className="h-4 w-4 text-[#2DD4BF]" />
          <span className="font-display text-sm font-bold tracking-tight">VerteX AEGIS</span>
          <span className="hidden text-xs text-[var(--aegis-text-muted)] sm:inline">
            · Candidate Examination Console
          </span>
          <Badge tone="warning" mono>
            DEV · MOCK
          </Badge>
        </div>

        <div className="flex items-center gap-2">
          <span className="hidden font-mono-tech text-xs text-[var(--aegis-text-secondary)] sm:inline">
            {session.user.username}
          </span>
          <button
            type="button"
            onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            aria-label="Toggle examination color theme"
            className="rounded-[5px] p-1.5 text-[var(--aegis-text-secondary)] hover:bg-[var(--aegis-bg-elevated)] cursor-pointer"
          >
            {theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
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
