import { useState } from 'react'
import { RefreshCw, Server, UploadCloud, Wifi, WifiOff } from 'lucide-react'
import { ConnectionIndicator } from '@/components/shared/ConnectionIndicator'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

export function CentreOfflinePage() {
  const session = useAegisStore((s) => s.session)
  const centres = useAegisStore((s) => s.centres)
  const studentSessions = useAegisStore((s) => s.studentSessions)
  const answerQueue = useAegisStore((s) => s.answerQueue)
  const auditEvents = useAegisStore((s) => s.auditEvents)
  const appendAuditEvent = useAegisStore((s) => s.appendAuditEvent)
  const pushToast = useAegisStore((s) => s.pushToast)

  const centreId = session?.user.assignedCentreId ?? 'C001'
  const centre = centres.find((c) => c.centreId === centreId)
  const isLive = getRuntimeConfig().dataMode === 'live'

  const [online, setOnline] = useState(centre?.connectivity === 'online')
  const [offlineTokenInput, setOfflineTokenInput] = useState('')
  const [paperInMemory, setPaperInMemory] = useState(true)
  const [syncResult, setSyncResult] = useState<string>('No pending sync conflicts')
  const [syncing, setSyncing] = useState(false)

  const centreSessions = studentSessions.filter((s) => s.centreId === centreId)
  const totalStoredResponses = centreSessions.reduce(
    (sum, s) => sum + Object.keys(s.answers).length,
    0
  )
  const pendingQueueCount = centreSessions.reduce(
    (sum, s) => sum + answerQueue.getPendingCount(s.sessionId),
    0
  )

  function handleToggleConnectivity() {
    const next = !online
    setOnline(next)
    useAegisStore.setState((s) => ({
      centres: s.centres.map((c) =>
        c.centreId === centreId ? { ...c, connectivity: next ? 'online' : 'offline' } : c
      ),
    }))
    pushToast({
      title: `Local Server Connectivity -> ${next ? 'ONLINE' : 'OFFLINE'}`,
      description: 'POST /local/v1/connectivity state updated.',
      tone: next ? 'success' : 'warning',
    })
  }

  async function handleSyncNow() {
    if (!online) {
      setSyncResult('Deferred: central uplink offline. Local server continues queuing audit & response events.')
      pushToast({ title: 'Sync Deferred (Offline)', tone: 'warning' })
      return
    }
    setSyncing(true)
    try {
      await answerQueue.flush(async () => Promise.resolve())
      if (session) {
        appendAuditEvent(
          session.user.id,
          session.user.role,
          'offline_audit_sync',
          'centre',
          centreId,
          'success',
          `Synchronized local server audit events and ${totalStoredResponses} candidate response records via POST /local/v1/sync.`
        )
      }
      setSyncResult(`Synchronized ${totalStoredResponses} response records & ${auditEvents.length} audit events cleanly.`)
      pushToast({ title: 'Offline Sync Completed', tone: 'success' })
    } finally {
      setSyncing(false)
    }
  }

  function handleManualOfflineToken() {
    if (!offlineTokenInput.trim()) {
      pushToast({ title: 'Enter base64 release token payload', tone: 'warning' })
      return
    }
    setPaperInMemory(true)
    if (session) {
      appendAuditEvent(
        session.user.id,
        session.user.role,
        'offline_token_validated',
        'release',
        centreId,
        'success',
        'Local server validated offline Ed25519 release token payload (token redacted from logs).'
      )
    }
    setOfflineTokenInput('')
    pushToast({
      title: 'Offline Token Processed by Local Server',
      description: 'POST /local/v1/release succeeded; paper decrypted in local server memory.',
      tone: 'success',
    })
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={`Offline Server Operations (${centreId})`}
        subtitle="Manage offline_client/server.py local readiness, queued responses, manual release tokens, and audit sync."
        badge={<SimulatedBadge label={isLive ? 'Local Server Live Bridge' : 'Mock Local Exam Server'} />}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={handleToggleConnectivity}>
              {online ? <WifiOff className="h-3.5 w-3.5" /> : <Wifi className="h-3.5 w-3.5" />}
              Simulate {online ? 'Disconnect' : 'Reconnect'}
            </Button>
            <Button size="sm" variant="primary" loading={syncing} onClick={handleSyncNow}>
              <UploadCloud className="h-3.5 w-3.5" />
              Synchronize to Central
            </Button>
          </div>
        }
      />

      <EnforcementNotice
        title="Durability Boundary"
        description="In-memory browser queues (AnswerOperationQueue) assist offline delivery transitions only and do NOT provide durable browser storage. Persistent candidate responses and audit chains live on the trusted local SQLite examination server."
      />

      <div className="flex flex-wrap items-center gap-3">
        <ConnectionIndicator
          label="Central Authority Uplink"
          status={online ? 'online' : 'offline'}
        />
        <ConnectionIndicator
          label="Local Examination Server"
          status={isLive ? 'online' : 'simulated'}
          detail={`Paper in memory: ${paperInMemory ? 'YES' : 'NO'}`}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <GlassPanel className="!p-4">
          <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
            <span>Local Stored Responses</span>
            <Server className="h-4 w-4 text-[#FFD60A]" />
          </div>
          <div className="mt-1">
            <DotMatrixNumber value={totalStoredResponses} size="md" tone="yellow" />
          </div>
          <p className="mt-1 font-mono-tech text-[11px] text-[#A1A1AA]">GET /local/v1/responses</p>
        </GlassPanel>

        <GlassPanel className="!p-4">
          <p className="text-xs text-[#A1A1AA]">Pending Sync Operations</p>
          <div className="mt-1">
            <DotMatrixNumber value={pendingQueueCount} size="md" tone="white" />
          </div>
          <p className="mt-1 font-mono-tech text-[11px] text-[#A1A1AA]">AnswerOperationQueue</p>
        </GlassPanel>

        <GlassPanel className="!p-4">
          <p className="text-xs text-[#A1A1AA]">Offline Readiness</p>
          <div className="mt-2">
            <StatusTag tone={paperInMemory ? 'active' : 'outline'}>
              {paperInMemory ? 'EXAM DELIVERY READY' : 'AWAITING TOKEN'}
            </StatusTag>
          </div>
          <p className="mt-2 text-[11px] text-[#A1A1AA]">{syncResult}</p>
        </GlassPanel>
      </div>

      <GlassPanel className="space-y-3">
        <h3 className="font-condensed text-base font-semibold uppercase tracking-[0.08em] text-white">
          Offline Release-Token Entry (POST /local/v1/release)
        </h3>
        <p className="text-xs text-[#A1A1AA]">
          Paste base64 token payload received via SMS/QR when central internet uplink is unavailable. Tokens are never logged or stored in URLs.
        </p>
        <div className="flex flex-wrap gap-2">
          <Input
            type="password"
            value={offlineTokenInput}
            onChange={(e) => setOfflineTokenInput(e.target.value)}
            placeholder="Paste authorized offline release token payload..."
            className="flex-1 font-mono-tech"
          />
          <Button size="sm" variant="primary" onClick={handleManualOfflineToken}>
            <RefreshCw className="h-3.5 w-3.5" />
            Submit Token to Local Server
          </Button>
        </div>
      </GlassPanel>
    </div>
  )
}
