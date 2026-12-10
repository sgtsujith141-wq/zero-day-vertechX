import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Bell, ChevronDown, FlaskConical, LogOut, Search, Settings } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Modal } from '@/components/ui/Modal'
import { DemoControlDrawer } from '@/features/demo/DemoControlDrawer'
import { LiveConnectionStatus } from '@/components/shared/LiveConnectionStatus'
import { liveLogout } from '@/services/live/auth'
import { cn } from '@/lib/cn'
import { canAccessRoute, ROLE_REGISTRY } from '@/security/permissions/registry'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

interface NavItem {
  label: string
  path: string
}

const ROLE_NAV_ITEMS: Record<string, NavItem[]> = {
  exam_authority: [
    { label: 'Overview', path: '/command' },
    { label: 'Examinations', path: '/examinations' },
    { label: 'GhostForge', path: '/ghostforge' },
    { label: 'Fairness', path: '/fairness' },
    { label: 'Centres', path: '/centres' },
    { label: 'Secure Release', path: '/release' },
    { label: 'GhostLedger', path: '/ghostledger' },
    { label: 'Incidents', path: '/incidents' },
    { label: 'Compliance', path: '/compliance' },
  ],
  trustee: [
    { label: 'Overview', path: '/trustee' },
    { label: 'Release Authorization', path: '/trustee/authorize' },
    { label: 'Trustee Status', path: '/trustee/status' },
    { label: 'Approval History', path: '/trustee/history' },
  ],
  centre_admin: [
    { label: 'Overview', path: '/centres' },
    { label: 'Paper Selection', path: '/centre/selection' },
    { label: 'Packages', path: '/centre/packages' },
    { label: 'Secure Release', path: '/release' },
    { label: 'Candidates', path: '/centre/candidates' },
    { label: 'Offline Operations', path: '/centre/offline' },
    { label: 'Audit', path: '/audit' },
  ],
  paper_setter: [
    { label: 'Overview', path: '/setter' },
    { label: 'Create Question', path: '/setter/new' },
    { label: 'My Questions', path: '/setter/questions' },
    { label: 'Submission Review', path: '/setter/review' },
  ],
  security_ops: [
    { label: 'Overview', path: '/investigator' },
    { label: 'Evidence Vault', path: '/investigator/evidence' },
    { label: 'GhostTrace', path: '/ghosttrace' },
    { label: 'GhostBrain', path: '/incidents' },
    { label: 'GhostResponse', path: '/investigator/response' },
    { label: 'Integrity', path: '/ghostledger' },
  ],
  super_admin: [
    { label: 'Maintenance', path: '/maintenance/admin' },
    { label: 'Users', path: '/admin/users' },
    { label: 'Audit', path: '/audit' },
    { label: 'Compliance', path: '/compliance' },
    { label: 'System Health', path: '/diagnostics' },
  ],
  candidate: [],
}

function formatUtcHeader(date: Date): string {
  const day = date.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', timeZone: 'UTC' })
  const time = date.toISOString().slice(11, 19)
  return `${day} · ${time} UTC`
}

export function AppShell({ children }: { children: ReactNode }) {
  const session = useAegisStore((s) => s.session)
  const incidents = useAegisStore((s) => s.incidents)
  const toasts = useAegisStore((s) => s.toasts)
  const dismissToast = useAegisStore((s) => s.dismissToast)
  const notifications = useAegisStore((s) => s.notifications)
  const clearNotifications = useAegisStore((s) => s.clearNotifications)

  const location = useLocation()
  const navigate = useNavigate()
  const runtime = getRuntimeConfig()

  const [utcNow, setUtcNow] = useState(() => new Date())
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [cmdOpen, setCmdOpen] = useState(false)
  const [cmdQuery, setCmdQuery] = useState('')
  const [demoOpen, setDemoOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)

  useEffect(() => {
    const id = window.setInterval(() => setUtcNow(new Date()), 1000)
    return () => window.clearInterval(id)
  }, [])

  const allowedNav = useMemo(() => {
    if (!session) return []
    const items = ROLE_NAV_ITEMS[session.user.role] ?? []
    return items.filter((item) => canAccessRoute(session.user.role, item.path))
  }, [session])

  const filteredCmdNav = useMemo(() => {
    const q = cmdQuery.trim().toLowerCase()
    if (!q) return allowedNav
    return allowedNav.filter((i) => i.label.toLowerCase().includes(q))
  }, [allowedNav, cmdQuery])

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCmdOpen((prev) => !prev)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  if (!session) return null
  const roleDef = ROLE_REGISTRY[session.user.role]
  const openIncidentsCount = incidents.filter((i) => i.status === 'open').length

  async function handleLogout() {
    setAccountMenuOpen(false)
    if (runtime.dataMode === 'live') {
      await liveLogout()
      useAegisStore.getState().setSession(null)
    } else {
      await getServices().auth.logout(session)
    }
    navigate('/login', { replace: true })
  }

  return (
    <div className="min-h-screen bg-black text-white">
      {/* Row 1 + Row 2 Horizontal Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-white/15 bg-black/95 backdrop-blur-md">
        {/* Row 1: Brand + Context + Time + User Menu */}
        <div className="mx-auto flex h-14 max-w-[1600px] items-center justify-between gap-2 px-3 sm:gap-4 sm:px-6">
          <div className="flex min-w-0 shrink items-center gap-3">
            <Link to={roleDef.landingRoute} className="font-condensed truncate text-sm font-bold tracking-[0.1em] uppercase whitespace-nowrap sm:text-lg sm:tracking-[0.12em]">
              <span className="text-white">VERTEX</span>
              <span className="mx-1 text-[#A1A1AA] sm:mx-1.5">/</span>
              <span className="text-[#FFD60A]">AEGIS</span>
            </Link>
            <span className="hidden h-4 w-px bg-white/25 sm:inline-block" aria-hidden="true" />
            <span className="hidden font-mono-tech text-[11px] uppercase tracking-[0.14em] text-[#A1A1AA] md:inline">
              EXAMINATION SECURITY PLATFORM
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-3">
            <span className="hidden font-mono-tech text-xs text-[#E3E5E8] lg:inline">
              {formatUtcHeader(utcNow)}
            </span>

            <span className="hidden border border-[#FFD60A]/60 px-2 py-0.5 font-mono-tech text-[10px] uppercase tracking-[0.08em] text-[#FFD60A] sm:inline">
              {runtime.dataMode === 'live' ? 'LIVE' : 'MOCK'}
            </span>

            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              aria-label="Open command search"
              className="hidden items-center gap-1.5 rounded-[8px] border border-white/20 bg-[#080809] px-2.5 py-1 text-xs text-[#A1A1AA] hover:border-white/40 hover:text-white xl:inline-flex cursor-pointer"
            >
              <Search className="h-3.5 w-3.5" />
              <kbd className="font-mono-tech text-[10px]">⌘K</kbd>
            </button>

            {runtime.dataMode === 'live' && (
              <span className="hidden lg:inline-flex">
                <LiveConnectionStatus />
              </span>
            )}
            {runtime.dataMode !== 'live' && (<button
              type="button"
              onClick={() => setDemoOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-[8px] border border-white/20 bg-[#080809] px-2.5 py-1 text-xs text-[#E3E5E8] hover:border-white/40 hover:text-white cursor-pointer"
            >
              <FlaskConical className="h-3.5 w-3.5 text-[#FFD60A]" />
              <span className="hidden sm:inline">Demo Panel</span>
            </button>)}

            <button
              type="button"
              onClick={() => setNotifOpen(true)}
              aria-label="Notifications"
              className="relative inline-flex items-center gap-1 rounded-[8px] border border-white/20 bg-[#080809] px-2.5 py-1 text-xs text-[#E3E5E8] hover:border-white/40 cursor-pointer"
            >
              <Bell className="h-3.5 w-3.5" />
              {(notifications.length > 0 || openIncidentsCount > 0) && (
                <span className="font-mono-tech text-[10px] font-semibold text-[#FFD60A]">
                  {notifications.length + openIncidentsCount}
                </span>
              )}
            </button>

            {/* Account Dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setAccountMenuOpen((o) => !o)}
                className="inline-flex items-center gap-1.5 rounded-[8px] border border-white/20 bg-[#080809] px-2.5 py-1 text-xs text-white hover:border-white/40 cursor-pointer"
              >
                <span className="hidden font-mono-tech text-[#A1A1AA] md:inline">
                  {roleDef.shortLabel} ·
                </span>
                <span className="max-w-[84px] truncate font-medium sm:max-w-[140px]">{session.user.displayName}</span>
                <ChevronDown className="h-3.5 w-3.5 text-[#A1A1AA]" />
              </button>

              {accountMenuOpen && (
                <div className="glass-panel absolute right-0 mt-2 w-52 p-2 z-50">
                  <div className="border-b border-white/15 px-2.5 pb-2 mb-1.5 text-xs">
                    <p className="font-semibold text-white truncate">{session.user.displayName}</p>
                    <p className="font-mono-tech text-[11px] text-[#A1A1AA]">{session.user.username}</p>
                  </div>
                  <Link
                    to="/settings"
                    onClick={() => setAccountMenuOpen(false)}
                    className="flex items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-xs text-[#E3E5E8] hover:bg-white/10"
                  >
                    <Settings className="h-3.5 w-3.5" />
                    Settings
                  </Link>
                  <button
                    type="button"
                    onClick={handleLogout}
                    aria-label="Sign out"
                    className="mt-0.5 flex w-full items-center gap-2 rounded-[6px] px-2.5 py-1.5 text-left text-xs text-white hover:bg-white/10 cursor-pointer"
                  >
                    <LogOut className="h-3.5 w-3.5 text-[#FFD60A]" />
                    Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Row 2: Role-Specific Horizontal Navigation with 3px Yellow Active Underline */}
        <nav
          aria-label="Role navigation"
          className="mx-auto flex max-w-[1600px] items-center gap-6 overflow-x-auto border-t border-white/10 px-4 sm:px-6"
        >
          {allowedNav.map((item) => {
            const active =
              location.pathname === item.path ||
              (item.path === '/investigator' && location.pathname === '/security-ops')
            return (
              <Link
                key={`${item.path}:${item.label}`}
                to={item.path}
                className={cn(
                  'whitespace-nowrap border-b-[3px] py-3 text-sm font-medium transition-colors',
                  active
                    ? 'border-[#FFD60A] text-white'
                    : 'border-transparent text-[#A1A1AA] hover:text-white'
                )}
              >
                {item.label}
              </Link>
            )
          })}
        </nav>
      </header>

      {/* Main Workspace */}
      <main className="mx-auto max-w-[1600px] px-4 py-6 sm:px-6">
        {children}
      </main>

      {/* Subtle Transient Toast */}
      {toasts.length > 0 && (
        <div
          aria-live="polite"
          className="fixed bottom-4 right-4 z-40 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
        >
          {toasts.slice(-1).map((t) => (
            <div
              key={t.id}
              className="glass-panel flex items-start justify-between gap-2 px-4 py-3 text-xs"
            >
              <div>
                <p className="font-semibold text-white">{t.title}</p>
                {t.description && <p className="mt-0.5 text-[#A1A1AA]">{t.description}</p>}
              </div>
              <button
                type="button"
                onClick={() => dismissToast(t.id)}
                className="text-xs text-[#A1A1AA] hover:text-white cursor-pointer"
                aria-label="Dismiss notification"
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Command Search Modal */}
      <Modal
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        title="Command Navigation"
        subtitle={`Permitted routes for ${roleDef.label}`}
      >
        <div className="space-y-3">
          <input
            type="text"
            value={cmdQuery}
            onChange={(e) => setCmdQuery(e.target.value)}
            placeholder="Filter accessible views..."
            className="h-10 w-full rounded-[8px] border border-white/25 bg-[#080809] px-3 text-sm text-white focus:border-[#FFD60A] focus:outline-none"
          />
          <div className="max-h-72 space-y-1 overflow-y-auto">
            {filteredCmdNav.map((item) => (
              <button
                key={`${item.path}:${item.label}`}
                type="button"
                onClick={() => {
                  navigate(item.path)
                  setCmdOpen(false)
                  setCmdQuery('')
                }}
                className="flex w-full items-center justify-between rounded-[8px] px-3 py-2 text-left text-sm text-white hover:bg-white/10 cursor-pointer"
              >
                <span>{item.label}</span>
                <span className="font-mono-tech text-xs text-[#A1A1AA]">{item.path}</span>
              </button>
            ))}
          </div>
        </div>
      </Modal>

      {/* Notification Inbox */}
      <Modal
        open={notifOpen}
        onClose={() => setNotifOpen(false)}
        title="Notification Inbox"
        subtitle={`${notifications.length} event(s) in current session`}
      >
        <div className="space-y-2.5 text-xs">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={clearNotifications}
              className="font-mono-tech text-xs text-[#FFD60A] hover:underline cursor-pointer"
            >
              Clear inbox
            </button>
          </div>
          {notifications.length === 0 ? (
            <p className="text-[#A1A1AA]">No session notifications recorded yet.</p>
          ) : (
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {notifications.map((n) => (
                <div key={n.id} className="rounded-[8px] border border-white/15 bg-[#080809] p-3">
                  <p className="font-semibold text-white">{n.title}</p>
                  {n.description && <p className="mt-0.5 text-[#A1A1AA]">{n.description}</p>}
                </div>
              ))}
            </div>
          )}
        </div>
      </Modal>

      {runtime.dataMode !== 'live' && <DemoControlDrawer open={demoOpen} onClose={() => setDemoOpen(false)} />}
    </div>
  )
}
