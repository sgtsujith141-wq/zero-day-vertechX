import { useEffect, useMemo, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { CheckCircle2, Clock, KeyRound, Lock, ShieldAlert, WifiOff } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { truncateHash } from '@/lib/format'
import { hasPermission } from '@/security/permissions/registry'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'
import type { EncryptedPackageView } from '@/types/generated/contracts'

export function SecureReleasePage() {
  const session = useAegisStore((s) => s.session)
  const releaseState = useAegisStore((s) => s.releaseState)
  const packages = useAegisStore((s) => s.packages)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [centreInput, setCentreInput] = useState('C001')
  const [countdownText, setCountdownText] = useState('')
  const [offlineToken, setOfflineToken] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [loading, setLoading] = useState(false)

  const approvedCount = releaseState.approvals.filter((a) => a.decision === 'approve').length
  const canExecute = hasPermission(session?.user.role, 'release:execute')

  const visiblePackages = useMemo(() => {
    if (session?.user.role === 'centre_admin') {
      return packages.filter((p) => p.centreId === session.user.assignedCentreId)
    }
    return packages
  }, [packages, session])

  useEffect(() => {
    const update = () => {
      const diff = Math.floor((new Date(releaseState.scheduledReleaseAt).getTime() - Date.now()) / 1000)
      if (diff <= 0) {
        setCountdownText('Window Open (T+' + Math.abs(diff) + 's)')
      } else {
        const mins = Math.floor(diff / 60)
        const secs = diff % 60
        setCountdownText(`T-${mins}m ${secs}s`)
      }
    }
    update()
    const id = window.setInterval(update, 1000)
    return () => window.clearInterval(id)
  }, [releaseState.scheduledReleaseAt])

  async function handleAttemptRelease(targetCentre?: string) {
    if (!session) return
    setLoading(true)
    try {
      const res = await getServices().release.attemptOnlineRelease(session, targetCentre)
      setStatusMessage({ ok: res.ok, text: res.message })
      pushToast({
        title: res.ok ? 'Release Authorized' : 'Release Rejected',
        description: res.message,
        tone: res.ok ? 'success' : 'warning',
      })
    } catch (err) {
      setStatusMessage({ ok: false, text: err instanceof Error ? err.message : 'Release error' })
    } finally {
      setLoading(false)
    }
  }

  async function handleOfflineToken() {
    if (!session) return
    setLoading(true)
    try {
      const res = await getServices().release.issueOfflineReleaseToken(session, centreInput)
      if (res.ok && res.token) {
        setOfflineToken(res.token)
        setStatusMessage({ ok: true, text: res.message })
      } else {
        setStatusMessage({ ok: false, text: res.message })
      }
    } finally {
      setLoading(false)
    }
  }

  const columns: ColumnDef<EncryptedPackageView, unknown>[] = [
    { accessorKey: 'packageId', header: 'Package ID', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
    { accessorKey: 'centreId', header: 'Centre', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
    { accessorKey: 'merkleRoot', header: 'Merkle Root', cell: (c) => <span className="font-mono-tech text-[11px]">{truncateHash(String(c.getValue()))}</span> },
    {
      accessorKey: 'integrityStatus',
      header: 'Integrity',
      cell: (c) => {
        const v = String(c.getValue())
        return <Badge tone={v === 'verified' ? 'success' : 'critical'}>{v}</Badge>
      },
    },
    {
      accessorKey: 'releaseMode',
      header: 'Mode',
      cell: (c) => <Badge tone={c.getValue() === 'online' ? 'intel' : 'warning'}>{String(c.getValue())}</Badge>,
    },
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title="Secure Distribution & Release Console"
        subtitle="Encrypted package registry, Merkle commitments, trustee quorum & scheduled release enforcement."
        badge={<SimulatedBadge label="Mock Release Gate" />}
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile
          label="Trustee Quorum"
          value={`${approvedCount} / ${releaseState.quorumRequired}`}
          tone={approvedCount >= releaseState.quorumRequired ? 'success' : 'warning'}
          icon={<KeyRound className="h-4 w-4" />}
        />
        <MetricTile
          label="Scheduled Countdown"
          value={countdownText}
          meta="Countdown alone never authorizes release"
          tone="intel"
          icon={<Clock className="h-4 w-4" />}
        />
        <MetricTile
          label="Release Status"
          value={releaseState.released ? 'RELEASED' : 'LOCKED'}
          tone={releaseState.released ? 'success' : 'default'}
          icon={<Lock className="h-4 w-4" />}
        />
        <MetricTile
          label="Offline Tokens Issued"
          value={releaseState.offlineTokensIssued}
          meta="Air-gapped centre workflow (synthetic demo QR)"
          tone="default"
          icon={<WifiOff className="h-4 w-4" />}
        />
      </div>

      <div className="flex items-center gap-4 rounded-[8px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] p-3 text-xs">
        <svg width="56" height="56" viewBox="0 0 7 7" className="shrink-0 rounded-[4px] border border-[var(--aegis-border)] bg-white p-1" aria-label="Synthetic offline release token QR">
          <rect x="0" y="0" width="2" height="2" fill="#000000" />
          <rect x="5" y="0" width="2" height="2" fill="#000000" />
          <rect x="0" y="5" width="2" height="2" fill="#000000" />
          <rect x="3" y="1" width="1" height="1" fill="#000000" />
          <rect x="2" y="3" width="3" height="1" fill="#000000" />
          <rect x="4" y="4" width="2" height="2" fill="#000000" />
        </svg>
        <div className="space-y-0.5">
          <div className="font-medium text-[var(--aegis-text)]">Offline Release Token & QR Presentation (Synthetic Demo)</div>
          <div className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
            Token Ref: DEMO-OFFLINE-TOKEN-{releaseState.examId} · Issued: {releaseState.offlineTokensIssued} · No real cryptographic secrets in bundle
          </div>
        </div>
      </div>

      {canExecute && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Release Gate & Verification Scenarios</CardTitle>
              <CardDescription>
                Mock service enforces both 3-of-5 trustee quorum and scheduled release timestamp.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={centreInput}
                onChange={(e) => setCentreInput(e.target.value)}
                className="w-40 font-mono-tech"
                placeholder="C001"
              />
              <Button size="sm" variant="primary" loading={loading} onClick={() => handleAttemptRelease(centreInput)}>
                <CheckCircle2 className="h-3.5 w-3.5" />
                Execute Online Release
              </Button>
              <Button size="sm" variant="outline" loading={loading} onClick={handleOfflineToken}>
                <WifiOff className="h-3.5 w-3.5" />
                Issue Offline Token
              </Button>
              <Button size="sm" variant="danger" loading={loading} onClick={() => handleAttemptRelease('C999')}>
                Test Invalid Centre
              </Button>
              <Button size="sm" variant="danger" loading={loading} onClick={() => handleAttemptRelease('C012')}>
                Test Corrupted Package (C012)
              </Button>
            </div>

            {statusMessage && (
              <div
                className={`flex items-center gap-2 rounded-[6px] border px-3 py-2 text-xs ${
                  statusMessage.ok
                    ? 'border-[#FFD60A]/40 bg-[#FFD60A]/10 text-[#FFD60A]'
                    : 'border-[#FFFFFF]/40 bg-[#FFFFFF]/10 text-[#FFFFFF]'
                }`}
              >
                <ShieldAlert className="h-4 w-4 shrink-0" />
                <span>{statusMessage.text}</span>
              </div>
            )}

            {offlineToken && (
              <div className="rounded-[6px] border border-[#FFD60A]/30 bg-[#FFD60A]/10 px-3 py-2 font-mono-tech text-xs text-[#FFD60A]">
                Offline Demonstration Token: <strong>{offlineToken}</strong>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <DataTable
        data={visiblePackages}
        columns={columns}
        searchPlaceholder="Search encrypted packages by ID or centre..."
      />
    </div>
  )
}
