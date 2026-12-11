/** Shared building blocks for live-mode workspace views (built only from the approved design components). */
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Radio } from 'lucide-react'
import { EmptyState } from '@/components/shared/EmptyState'
import { ErrorState } from '@/components/shared/ErrorState'
import { LoadingState } from '@/components/shared/LoadingState'
import { StatusTag, type StatusTagTone } from '@/components/shared/StatusTag'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { describeError } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'

export function LiveBadge({ label = 'Live backend' }: { label?: string }) {
  return (
    <Badge tone="neutral" mono title="Data and actions are served by the live backend; nothing on this page is simulated">
      <Radio className="h-3 w-3" />
      <span>{label}</span>
    </Badge>
  )
}

export function QueryView<T>({
  query,
  title,
  children,
}: {
  query: { data?: T; isLoading: boolean; error: unknown; refetch: () => unknown }
  title: string
  children: (data: T) => ReactNode
}) {
  const status = query.error ? (query.error as { status?: number }).status : undefined
  const msg = query.error ? (query.error instanceof Error ? query.error.message : String(query.error)) : ''
  // Lifecycle "not yet" answers (exam not created, centre not registered, assignments not frozen) are not failures:
  // they are shown as empty states and re-checked, so the page fills in by itself once the step happens.
  const notYet = status === 404 && /unknown exam|unknown centre|not frozen/i.test(msg)
  const refetch = query.refetch
  useEffect(() => {
    if (!notYet) return
    const t = window.setInterval(() => void refetch(), 10_000)
    return () => window.clearInterval(t)
  }, [notYet, refetch])
  if (query.isLoading) return <LoadingState title={`Loading ${title}`} detail="Contacting the live backend" />
  if (query.error) {
    if (notYet) {
      const description = /unknown exam/i.test(msg)
        ? `${msg.replace(/^.*unknown exam/i, 'Examination')} has not been created by the Central Authority yet.`
        : /unknown centre/i.test(msg)
          ? `${msg.replace(/^.*unknown centre/i, 'Centre')} has not been registered by the Central Authority yet.`
          : 'Assignments have not been frozen yet; this appears after the Central Authority freezes them.'
      return (
        <EmptyState
          title={`No ${title} yet`}
          description={`${description} This page checks again every 10 seconds.`}
          action={<Button size="sm" variant="secondary" onClick={() => void refetch()}>Check again</Button>}
        />
      )
    }
    return (
      <ErrorState
        title={`${title} unavailable`}
        message={describeError(query.error)}
        statusCode={status || undefined}
        onRetry={() => void query.refetch()}
      />
    )
  }
  if (query.data === undefined) return <EmptyState title={`No ${title}`} description="The backend returned no data." />
  return <>{children(query.data)}</>
}

/**
 * Run a backend action at most once at a time (prevents duplicate submissions), report the real outcome,
 * and refresh every live query so all dashboards show the new server state.
 */
export function useAction() {
  const qc = useQueryClient()
  const pushToast = useAegisStore((s) => s.pushToast)
  const inflight = useRef(false)
  const [busy, setBusy] = useState<string | null>(null)
  const run = useCallback(
    async <T,>(label: string, fn: () => Promise<T>, success?: (r: T) => string): Promise<T | undefined> => {
      if (inflight.current) return undefined
      inflight.current = true
      setBusy(label)
      try {
        const r = await fn()
        pushToast({ title: label, description: success ? success(r) : 'Completed', tone: 'success' })
        return r
      } catch (err) {
        pushToast({ title: `${label} rejected`, description: describeError(err), tone: 'critical' })
        return undefined
      } finally {
        inflight.current = false
        setBusy(null)
        await qc.invalidateQueries({ queryKey: ['live'] })
      }
    },
    [pushToast, qc]
  )
  return { run, busy }
}

export function KV({ rows }: { rows: Array<[string, ReactNode]> }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-[max-content_1fr]">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="font-mono-tech text-[11px] uppercase tracking-[0.08em] text-[#A1A1AA]">{k}</dt>
          <dd className="min-w-0 break-all text-[#E3E5E8]">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

export function Tag({ ok, children, warn }: { ok?: boolean; warn?: boolean; children: ReactNode }) {
  const tone: StatusTagTone = ok ? 'active' : warn ? 'outline' : 'muted'
  return <StatusTag tone={tone}>{children}</StatusTag>
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="mb-3 font-condensed text-sm font-bold uppercase tracking-[0.1em] text-[#FFD60A]">{children}</h2>
}

export function NoExam() {
  return (
    <EmptyState
      title="No examination yet"
      description="The Central Authority has not created an examination on this backend. Nothing is shown until one exists."
    />
  )
}

export function Mono({ children }: { children: ReactNode }) {
  return <span className="font-mono-tech text-xs">{children}</span>
}

export function short(hex: string | null | undefined, n = 16): string {
  if (!hex) return '—'
  return hex.length > n ? `${hex.slice(0, n)}…` : hex
}
