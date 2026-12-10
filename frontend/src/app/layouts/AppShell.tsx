import { useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  Activity,
  AlertTriangle,
  Bell,
  Building2,
  CheckSquare,
  Command,
  Cpu,
  FileSearch,
  FlaskConical,
  KeyRound,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  PenTool,
  Scale,
  Settings,
  Shield,
  ShieldCheck,
  Users,
  X,
} from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { StatusDot } from '@/components/shared/StatusDot'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Modal } from '@/components/ui/Modal'
import { DemoControlDrawer } from '@/features/demo/DemoControlDrawer'
import { cn } from '@/lib/cn'
import { canAccessRoute, ROLE_REGISTRY } from '@/security/permissions/registry'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

interface NavItem {
  label: string
  path: string
  icon: ReactNode
  group: string
}

const ALL_NAV_ITEMS: NavItem[] = [
  { label: 'Overview', path: '/command', icon: <LayoutDashboard className="h-4 w-4" />, group: 'Operations' },
  { label: 'Overview', path: '/security-ops', icon: <LayoutDashboard className="h-4 w-4" />, group: 'Investigation' },
  { label: 'GhostTrace', path: '/ghosttrace', icon: <FileSearch className="h-4 w-4" />, group: 'Investigation' },
  { label: 'GhostBrain', path: '/incidents?view=ghostbrain', icon: <Cpu className="h-4 w-4" />, group: 'Investigation' },
  { label: 'Evidence Vault', path: '/ghosttrace?tab=evidence', icon: <ShieldCheck className="h-4 w-4" />, group: 'Investigation' },
  { label: 'Incidents', path: '/incidents', icon: <AlertTriangle className="h-4 w-4" />, group: 'Investigation' },

  { label: 'Audit Trail', path: '/audit', icon: <CheckSquare className="h-4 w-4" />, group: 'Security Assurance' },
  { label: 'Compliance', path: '/compliance', icon: <CheckSquare className="h-4 w-4" />, group: 'Security Assurance' },
  { label: 'Integrity Verification', path: '/audit?view=integrity', icon: <Shield className="h-4 w-4" />, group: 'Security Assurance' },

  { label: 'System Health', path: '/diagnostics', icon: <Activity className="h-4 w-4" />, group: 'Infrastructure' },
  { label: 'Connectivity', path: '/centres', icon: <Building2 className="h-4 w-4" />, group: 'Infrastructure' },
  { label: 'Integrations', path: '/diagnostics?view=integrations', icon: <Cpu className="h-4 w-4" />, group: 'Infrastructure' },

  { label: 'Generation', path: '/ghostforge', icon: <Cpu className="h-4 w-4" />, group: 'Operations' },
  { label: 'Fairness', path: '/fairness', icon: <Scale className="h-4 w-4" />, group: 'Operations' },
  { label: 'Centres', path: '/centres', icon: <Building2 className="h-4 w-4" />, group: 'Operations' },
  { label: 'Release', path: '/release', icon: <Lock className="h-4 w-4" />, group: 'Security' },
  { label: 'Pending Authorizations', path: '/trustee', icon: <KeyRound className="h-4 w-4" />, group: 'Security' },
  { label: 'My Questions', path: '/setter', icon: <PenTool className="h-4 w-4" />, group: 'Authoring' },
  { label: 'Users', path: '/admin/users', icon: <Users className="h-4 w-4" />, group: 'Governance' },
  { label: 'Settings', path: '/settings', icon: <Settings className="h-4 w-4" />, group: 'System' },
]

export function AppShell({ children }: { children: ReactNode }) {
  const session = useAegisStore((s) => s.session)
  const sidebarCollapsed = useAegisStore((s) => s.sidebarCollapsed)
  const setSidebarCollapsed = useAegisStore((s) => s.setSidebarCollapsed)
  const incidents = useAegisStore((s) => s.incidents)
  const toasts = useAegisStore((s) => s.toasts)
  const dismissToast = useAegisStore((s) => s.dismissToast)
  const notifications = useAegisStore((s) => s.notifications)
  const clearNotifications = useAegisStore((s) => s.clearNotifications)

  const location = useLocation()
  const navigate = useNavigate()
  const runtime = getRuntimeConfig()

  const [cmdOpen, setCmdOpen] = useState(false)
  const [cmdQuery, setCmdQuery] = useState('')
  const [demoOpen, setDemoOpen] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)

  const allowedNav = useMemo(() => {
    if (!session) return []
    return ALL_NAV_ITEMS.filter((item) => {
      const basePath = item.path.split('?')[0]!
      if (!canAccessRoute(session.user.role, basePath)) return false
      if (session.user.role === 'security_ops') {
        return ['Investigation', 'Security Assurance', 'Infrastructure', 'System'].includes(item.group)
      }
      if (item.group === 'Investigation' || item.group === 'Security Assurance') {
        if (session.user.role !== 'exam_authority' && session.user.role !== 'super_admin' && session.user.role !== 'centre_admin') {
          return false
        }
        return !item.path.includes('?') && item.path !== '/security-ops'
      }
      if (item.group === 'Infrastructure') {
        return !item.path.includes('?') && session.user.role === 'super_admin' && item.path === '/diagnostics'
      }
      return true
    })
  }, [session])

  const groupedNav = useMemo(() => {
    const groups = new Map<string, NavItem[]>()
    for (const item of allowedNav) {
      const list = groups.get(item.group) ?? []
      list.push(item)
      groups.set(item.group, list)
    }
    return Array.from(groups.entries())
  }, [allowedNav])

  const filteredCmdNav = useMemo(() => {
    const q = cmdQuery.trim().toLowerCase()
    if (!q) return allowedNav
    return allowedNav.filter(
      (i) => i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q)
    )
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
  const currentNav = allowedNav.find((n) => location.pathname.startsWith(n.path))

  async function handleLogout() {
    await getServices().auth.logout(session)
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex min-h-screen bg-[var(--aegis-bg-app)] text-[var(--aegis-text-primary)]">
      {/* Mobile Backdrop */}
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 md:hidden"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      {/* Sidebar (mobile slide-over + desktop collapsible rail) */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 flex shrink-0 flex-col border-r border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] transition-[width,transform] duration-150 md:static',
          mobileNavOpen ? 'translate-x-0 w-60' : '-translate-x-full md:translate-x-0',
          sidebarCollapsed ? 'md:w-16' : 'md:w-60'
        )}
      >
        <div className="flex h-12 items-center justify-between border-b border-[var(--aegis-border)] px-3">
          {(!sidebarCollapsed || mobileNavOpen) && (
            <div className="flex items-center gap-2 overflow-hidden">
              <Shield className="h-4 w-4 shrink-0 text-[#FF6B2B]" />
              <span className="font-display truncate text-sm font-bold tracking-tight">
                VerteX AEGIS
              </span>
            </div>
          )}
          <button
            type="button"
            onClick={() => {
              if (mobileNavOpen) {
                setMobileNavOpen(false)
              } else {
                setSidebarCollapsed(!sidebarCollapsed)
              }
            }}
            aria-label="Toggle sidebar"
            className="rounded-[5px] p-1.5 text-[var(--aegis-text-secondary)] hover:bg-[var(--aegis-bg-elevated)] hover:text-[var(--aegis-text-primary)] cursor-pointer"
          >
            {mobileNavOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 space-y-4 overflow-y-auto px-2 py-3" aria-label="Role navigation">
          {groupedNav.map(([groupName, items]) => (
            <div key={groupName} className="space-y-0.5">
              {(!sidebarCollapsed || mobileNavOpen) && (
                <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--aegis-text-muted)]">
                  {groupName}
                </p>
              )}
              {items.map((item) => {
                const active =
                  location.pathname === item.path || location.pathname.startsWith(`${item.path}/`)
                return (
                  <Link
                    key={item.path}
                    to={item.path}
                    title={item.label}
                    onClick={() => setMobileNavOpen(false)}
                    className={cn(
                      'flex items-center gap-2.5 rounded-[5px] border-l-2 px-2.5 py-1.5 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF6B2B]/60',
                      active
                        ? 'border-l-[#FF6B2B] bg-[#FF6B2B]/12 text-[#FF6B2B]'
                        : 'border-l-transparent text-[var(--aegis-text-secondary)] hover:bg-[var(--aegis-bg-elevated)] hover:text-[var(--aegis-text-primary)]'
                    )}
                  >
                    <span className="shrink-0">{item.icon}</span>
                    {(!sidebarCollapsed || mobileNavOpen) && (
                      <span className="truncate">{item.label}</span>
                    )}
                  </Link>
                )
              })}
            </div>
          ))}
        </nav>

        <div className="border-t border-[var(--aegis-border)] p-2.5 text-[11px]">
          {!sidebarCollapsed || mobileNavOpen ? (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[var(--aegis-text-muted)]">Role</span>
                <Badge tone="accent">{roleDef.shortLabel}</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[var(--aegis-text-muted)]">Provider</span>
                <span className="font-mono-tech text-[var(--aegis-text-secondary)]">
                  {runtime.dataMode.toUpperCase()}
                </span>
              </div>
            </div>
          ) : (
            <div className="flex justify-center">
              <StatusDot tone="accent" />
            </div>
          )}
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 sm:px-4">
          <div className="flex min-w-0 items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-[5px] p-1.5 text-[var(--aegis-text-secondary)] hover:bg-[var(--aegis-bg-elevated)] md:hidden cursor-pointer"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="hidden text-[var(--aegis-text-muted)] sm:inline">AEGIS</span>
            <span className="hidden text-[var(--aegis-text-muted)] sm:inline">/</span>
            <span className="truncate font-medium text-[var(--aegis-text-primary)]">
              {currentNav?.label ?? 'Workspace'}
            </span>
            <Badge tone="warning" mono className="hidden lg:inline-flex">
              DEV · {runtime.dataMode.toUpperCase()} MODE
            </Badge>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2">
            <Button
              size="xs"
              variant="outline"
              onClick={() => setCmdOpen(true)}
              className="hidden md:inline-flex"
            >
              <Command className="h-3 w-3" />
              <span>Search</span>
              <kbd className="font-mono-tech ml-1 rounded bg-[var(--aegis-bg-elevated)] px-1 text-[10px]">
                Ctrl+K
              </kbd>
            </Button>

            <Button size="xs" variant="outline" onClick={() => setDemoOpen(true)}>
              <FlaskConical className="h-3.5 w-3.5 text-[#F59E0B]" />
              <span className="hidden sm:inline">Demo Panel</span>
            </Button>

            <Button
              size="xs"
              variant="ghost"
              onClick={() => setNotifOpen((v) => !v)}
              aria-label="Notification centre"
            >
              <Bell className="h-3.5 w-3.5" />
              {(notifications.length > 0 || openIncidentsCount > 0) && (
                <span className="font-mono-tech rounded-full bg-[#FF6B2B]/20 px-1.5 text-[10px] text-[#FF6B2B]">
                  {notifications.length + openIncidentsCount}
                </span>
              )}
            </Button>

            <div className="flex items-center gap-2 border-l border-[var(--border)] pl-2">
              <div className="hidden text-right leading-tight sm:block">
                <p className="text-xs font-medium text-[var(--aegis-text-primary)]">
                  {session.user.displayName}
                </p>
                <p className="font-mono-tech text-[10px] text-[var(--aegis-text-muted)]">
                  {session.sessionId}
                </p>
              </div>
              <Button size="xs" variant="ghost" onClick={handleLogout} title="Sign out" aria-label="Sign out">
                <LogOut className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 overflow-y-auto p-4 md:p-6">{children}</main>
      </div>

      {/* Command Palette */}
      <Modal
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        title="AEGIS Command Palette"
        subtitle="Jump to any route authorized for your active role."
        size="md"
      >
        <div className="space-y-3">
          <Input
            autoFocus
            value={cmdQuery}
            onChange={(e) => setCmdQuery(e.target.value)}
            placeholder="Type workspace or tool name..."
          />
          <div className="max-h-72 space-y-1 overflow-y-auto">
            {filteredCmdNav.map((item) => (
              <button
                key={item.path}
                type="button"
                onClick={() => {
                  navigate(item.path)
                  setCmdOpen(false)
                  setCmdQuery('')
                }}
                className="flex w-full items-center justify-between rounded-[6px] px-3 py-2 text-left text-xs hover:bg-[var(--aegis-bg-elevated)] cursor-pointer"
              >
                <span className="flex items-center gap-2.5 font-medium text-[var(--aegis-text-primary)]">
                  {item.icon}
                  {item.label}
                </span>
                <span className="font-mono-tech text-[10px] text-[var(--aegis-text-muted)]">
                  {item.group}
                </span>
              </button>
            ))}
          </div>
        </div>
      </Modal>

      {/* Demo Control Drawer */}
      <DemoControlDrawer open={demoOpen} onClose={() => setDemoOpen(false)} />

      {/* Notification Centre Popover */}
      {notifOpen && (
        <div
          role="region"
          aria-label="Notification centre"
          className="fixed top-13 right-4 z-50 w-80 rounded-[8px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] p-3 shadow-xl"
        >
          <div className="mb-2 flex items-center justify-between border-b border-[var(--aegis-border)] pb-2">
            <span className="text-xs font-semibold">Notification Centre</span>
            <div className="flex items-center gap-2">
              {notifications.length > 0 && (
                <button
                  type="button"
                  onClick={clearNotifications}
                  className="text-[11px] text-[#38BDF8] hover:underline cursor-pointer"
                >
                  Clear
                </button>
              )}
              <button
                type="button"
                onClick={() => setNotifOpen(false)}
                aria-label="Close notification centre"
                className="text-[var(--aegis-text-muted)] hover:text-[var(--aegis-text-primary)] cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
          <div className="max-h-64 space-y-1.5 overflow-y-auto text-xs">
            {notifications.length === 0 ? (
              <p className="py-4 text-center text-[var(--aegis-text-muted)]">No recent notifications.</p>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className="rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-2.5 py-2"
                >
                  <p className="font-medium text-[var(--aegis-text-primary)]">{n.title}</p>
                  {n.description && (
                    <p className="mt-0.5 text-[11px] text-[var(--aegis-text-secondary)]">
                      {n.description}
                    </p>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Transient Non-Blocking Toast */}
      {toasts.length > 0 && (
        <div className="pointer-events-none fixed top-14 left-1/2 z-50 flex w-80 -translate-x-1/2 flex-col gap-1.5">
          {toasts.map((t) => (
            <div
              key={t.id}
              className="pointer-events-auto flex items-start justify-between gap-2 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)]/95 px-3 py-2 text-xs shadow-lg backdrop-blur-xs"
            >
              <div>
                <p className="font-semibold text-[var(--aegis-text-primary)]">{t.title}</p>
                {t.description && (
                  <p className="mt-0.5 text-[11px] text-[var(--aegis-text-secondary)]">
                    {t.description}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismissToast(t.id)}
                aria-label="Dismiss notification"
                className="text-[var(--aegis-text-muted)] hover:text-[var(--aegis-text-primary)] cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
