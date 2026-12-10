import type { ReactNode } from 'react'
import { LogOut } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { ConnectionIndicator } from '@/components/shared/ConnectionIndicator'
import { Button } from '@/components/ui/Button'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

/**
 * Isolated, distraction-free Candidate Examination Layout.
 * Intentionally excludes administrative navigation, global search, Ctrl+K palette,
 * Demo Panel switcher, forensic modules, and multi-role tools.
 */
export function ExamLayout({ children }: { children: ReactNode }) {
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const navigate = useNavigate()
  const runtime = getRuntimeConfig()

  if (!session) return null

  async function handleLogout() {
    await getServices().auth.logout(session)
    navigate('/login', { replace: true })
  }

  return (
    <div data-testid="exam-layout" className="flex min-h-screen flex-col bg-black text-white">
      <header className="sticky top-0 z-30 border-b border-white/15 bg-black/95 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-3 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <span className="font-condensed shrink-0 text-base font-bold uppercase tracking-[0.12em]">
              <span className="text-white">VERTEX</span>
              <span className="mx-1.5 text-[#A1A1AA]">/</span>
              <span className="text-[#FFD60A]">CANDIDATE</span>
            </span>
            <span className="hidden h-4 w-px bg-white/20 sm:inline-block" aria-hidden="true" />
            <span className="hidden truncate font-mono-tech text-xs text-[#A1A1AA] md:inline">
              {examConfig.examId} · {examConfig.title}
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-2.5">
            <ConnectionIndicator
              label="Local Exam Server"
              status={runtime.dataMode === 'live' ? 'online' : 'simulated'}
            />
            <span className="hidden font-mono-tech text-xs text-[#E3E5E8] sm:inline">
              {session.user.username}
            </span>
            <Button size="xs" variant="secondary" onClick={handleLogout} aria-label="Sign out">
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign Out</span>
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">{children}</main>
    </div>
  )
}
