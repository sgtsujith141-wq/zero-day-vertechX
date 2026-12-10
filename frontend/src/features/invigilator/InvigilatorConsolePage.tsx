import { useState } from 'react'
import { CheckCircle2, Eye, Lock, Play, ShieldAlert } from 'lucide-react'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

export function InvigilatorConsolePage() {
  const session = useAegisStore((s) => s.session)
  const terminals = useAegisStore((s) => s.terminals)
  const studentSessions = useAegisStore((s) => s.studentSessions)
  const incidents = useAegisStore((s) => s.incidents)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [reason, setReason] = useState('Suspected unauthorized device near terminal.')
  const [busyId, setBusyId] = useState<string | null>(null)

  const suspendedCount = studentSessions.filter((s) => s.securityState === 'suspended').length
  const activeCount = studentSessions.filter(
    (s) => s.securityState === 'active' || s.securityState === 'resumed'
  ).length

  async function handleSuspend(sessionId: string) {
    if (!session) return
    setBusyId(sessionId)
    try {
      await getServices().exam.suspendSession(session, sessionId, reason)
      pushToast({ title: `Session ${sessionId} suspended`, tone: 'warning' })
    } finally {
      setBusyId(null)
    }
  }

  async function handleAuthorizeRecovery(sessionId: string) {
    if (!session) return
    setBusyId(sessionId)
    try {
      await getServices().exam.authorizeRecovery(
        session,
        sessionId,
        'Invigilator verified terminal and desk clearance.'
      )
      pushToast({ title: `Recovery authorized for ${sessionId}`, tone: 'success' })
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Invigilator Command Console"
        subtitle={`Centre ${session?.user.assignedCentreId ?? 'C001'} · Hall ${session?.user.assignedHallId ?? 'HALL-A'}`}
      />

      <div className="grid gap-3 sm:grid-cols-4">
        <MetricTile label="Hall Terminals" value={terminals.length} tone="intel" icon={<Eye className="h-4 w-4" />} />
        <MetricTile label="Active Sessions" value={activeCount} tone="success" />
        <MetricTile label="Suspended Sessions" value={suspendedCount} tone={suspendedCount > 0 ? 'critical' : 'default'} />
        <MetricTile label="Centre Incidents" value={incidents.length} tone="warning" />
      </div>

      {/* Terminal Matrix */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Hall Terminal Monitoring Matrix</CardTitle>
            <CardDescription>Live synthetic status without continuous camera surveillance.</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-4">
            {terminals.map((t) => (
              <div
                key={t.terminalId}
                className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono-tech font-semibold">{t.terminalId}</span>
                  <Badge
                    tone={
                      t.status === 'in_exam'
                        ? 'success'
                        : t.status === 'suspended'
                          ? 'critical'
                          : t.status === 'offline'
                            ? 'neutral'
                            : 'intel'
                    }
                  >
                    {t.status}
                  </Badge>
                </div>
                <p className="mt-1 font-mono-tech text-[10px] text-[var(--aegis-text-muted)]">
                  {t.osProfile} · {t.activeSessionId ?? 'Unassigned'}
                </p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Candidate Session Control */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Candidate Sessions & GhostKill Recovery</CardTitle>
            <CardDescription>
              Suspending a session conceals questions on the student console while preserving saved answers.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center gap-2">
            <Input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Suspension / incident reason..."
              className="text-xs"
            />
          </div>

          {studentSessions.map((s) => (
            <div
              key={s.sessionId}
              className="flex flex-wrap items-center justify-between gap-3 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3.5 text-xs"
            >
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono-tech font-semibold">{s.sessionId}</span>
                  <Badge tone="neutral">{s.candidateRef}</Badge>
                  <Badge
                    tone={
                      s.securityState === 'suspended'
                        ? 'critical'
                        : s.securityState === 'recovery_authorized'
                          ? 'intel'
                          : s.securityState === 'submitted'
                            ? 'success'
                            : 'accent'
                    }
                  >
                    {s.securityState}
                  </Badge>
                </div>
                <p className="mt-1 text-[11px] text-[var(--aegis-text-secondary)]">
                  Terminal: <span className="font-mono-tech">{s.terminalId}</span> · Saved answers:{' '}
                  <strong>{Object.keys(s.answers).length}</strong>
                  {s.suspensionReason ? ` · Reason: ${s.suspensionReason}` : ''}
                </p>
              </div>

              <div className="flex flex-wrap gap-2">
                {s.securityState !== 'suspended' && s.securityState !== 'submitted' && (
                  <Button
                    size="xs"
                    variant="danger"
                    loading={busyId === s.sessionId}
                    onClick={() => handleSuspend(s.sessionId)}
                  >
                    <Lock className="h-3 w-3" />
                    Suspend Session
                  </Button>
                )}
                {s.securityState === 'suspended' && (
                  <Button
                    size="xs"
                    variant="primary"
                    loading={busyId === s.sessionId}
                    onClick={() => handleAuthorizeRecovery(s.sessionId)}
                  >
                    <Play className="h-3 w-3" />
                    Authorize Recovery
                  </Button>
                )}
                {s.securityState === 'recovery_authorized' && (
                  <span className="inline-flex items-center gap-1 text-[#4ADE80]">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Awaiting Candidate Resume
                  </span>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <div className="flex items-center gap-2 text-xs text-[var(--aegis-text-muted)]">
        <ShieldAlert className="h-4 w-4" />
        <span>Uncertain detections never automatically disqualify a candidate.</span>
      </div>
    </div>
  )
}
