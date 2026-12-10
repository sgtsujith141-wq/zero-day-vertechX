import { useMemo, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { AlertTriangle, Download, Plus } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Drawer } from '@/components/ui/Drawer'
import { Input, Select } from '@/components/ui/Input'
import { downloadJson, formatTimestamp } from '@/lib/format'
import { hasPermission } from '@/security/permissions/registry'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { httpExamLifecycle } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'
import type { IncidentEventType, SecurityIncident } from '@/types/generated/contracts'

const SIMULATED_EVENTS: Array<{ type: IncidentEventType; label: string }> = [
  { type: 'suspected_external_phone', label: 'Invigilator Report: Suspected Unauthorized Device' },
  { type: 'unauthorized_application', label: 'Unauthorized Application' },
  { type: 'screen_sharing_violation', label: 'Screen-Sharing Policy Violation' },
  { type: 'external_display_connection', label: 'External Display Connection' },
  { type: 'device_integrity_failure', label: 'Device-Integrity Failure' },
  { type: 'network_interruption', label: 'Network Interruption' },
]

export function IncidentsPage() {
  const session = useAegisStore((s) => s.session)
  const incidents = useAegisStore((s) => s.incidents)
  const addForensicGrant = useAegisStore((s) => s.addForensicGrant)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [selected, setSelected] = useState<SecurityIncident | null>(null)
  const [simType, setSimType] = useState<IncidentEventType>('suspected_external_phone')
  const [noteInput, setNoteInput] = useState('')
  const [grantReason, setGrantReason] = useState('Pre-release triage for suspected external channel')
  const [grantTtl, setGrantTtl] = useState('60')

  const isCentralAuthority = session?.user.role === 'exam_authority'
  const canManage = hasPermission(session?.user.role, 'incident:manage')
  const scopedIncidents = useMemo(() => {
    if (hasPermission(session?.user.role, 'incident:read_all')) return incidents
    return incidents.filter((i) => i.centreId === session?.user.assignedCentreId)
  }, [incidents, session])

  async function handleSimulateEvent() {
    if (!session) return
    const created = await getServices().incidents.reportIncident(session, {
      centreId: session.user.assignedCentreId ?? 'C001',
      hallId: session.user.assignedHallId ?? 'HALL-A',
      terminalId: 'TERM-C001-03',
      sessionId: 'SES-C001-001',
      eventType: simType,
      detectionMethod: 'invigilator_report',
      availableEvidence: `Manual / policy incident report (${simType}). Automated camera surveillance is disabled by scope policy.`,
    })
    pushToast({ title: `Incident ${created.incidentId} transmitted`, tone: 'warning' })
  }

  async function handleUpdateStatus(status: SecurityIncident['status']) {
    if (!session || !selected) return
    const updated = await getServices().incidents.updateIncidentStatus(
      session,
      selected.incidentId,
      status,
      noteInput || `Status updated to ${status}`
    )
    setSelected(updated)
    setNoteInput('')
    pushToast({ title: `Incident ${updated.incidentId} -> ${status}`, tone: 'info' })
  }

  async function handleGhostBrainReview(
    decision: 'accepted' | 'rejected' | 'needs_more_evidence'
  ) {
    if (!session || !selected) return
    const examId = useAegisStore.getState().examConfig.examId
    const reviewStatus: SecurityIncident['status'] =
      decision === 'accepted'
        ? 'investigating'
        : decision === 'needs_more_evidence'
          ? 'acknowledged'
          : 'resolved'
    const comment = noteInput.trim() || `GhostBrain review decision: ${decision}`

    if (getRuntimeConfig().dataMode === 'live') {
      try {
        await httpExamLifecycle.submitIncidentReview(
          examId,
          selected.incidentId,
          {
            decision,
            idempotency_key: `rev-${selected.incidentId}-${Date.now()}`,
            comment,
          },
          session.sessionId
        )
      } catch (err) {
        pushToast({
          title: 'GhostBrain Review Failed',
          description: err instanceof Error ? err.message : 'Unable to submit live review.',
          tone: 'critical',
        })
        return
      }
    }

    const updated = await getServices().incidents.updateIncidentStatus(
      session,
      selected.incidentId,
      reviewStatus,
      `[GhostBrain D047 review: ${decision} · executed: false] ${comment}`
    )
    setSelected(updated)
    setNoteInput('')
    pushToast({
      title: `Review Recorded (${decision})`,
      description: 'Advisory decision persisted; automated execution remains disabled (executed: false).',
      tone: 'success',
    })
  }

  const columns = useMemo<ColumnDef<SecurityIncident, unknown>[]>(
    () => [
      { accessorKey: 'incidentId', header: 'Incident ID', cell: (c) => <span className="font-mono-tech font-semibold">{String(c.getValue())}</span> },
      { accessorKey: 'centreId', header: 'Centre', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
      { accessorKey: 'terminalId', header: 'Terminal', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
      { accessorKey: 'eventType', header: 'Event Type', cell: (c) => <Badge tone="warning" mono>{String(c.getValue())}</Badge> },
      {
        accessorKey: 'status',
        header: 'Status',
        cell: (c) => {
          const v = String(c.getValue())
          return <Badge tone={v === 'resolved' ? 'success' : v === 'escalated' ? 'critical' : 'intel'}>{v}</Badge>
        },
      },
      { accessorKey: 'timestamp', header: 'Timestamp', cell: (c) => <span className="font-mono-tech text-[11px]">{formatTimestamp(String(c.getValue()))}</span> },
    ],
    []
  )

  async function handleIssueEarlyAccessGrant() {
    if (!session || !selected) return
    const examId = useAegisStore.getState().examConfig.examId
    const ttlMinutes = Math.max(15, Number(grantTtl) || 60)
    if (getRuntimeConfig().dataMode === 'live') {
      try {
        await httpExamLifecycle.issueForensicGrant(
          examId,
          {
            incident_id: selected.incidentId,
            reason: grantReason.trim() || 'Authorized pre-release forensic inspection',
            scopes: ['forensics:papers', 'forensics:bank', 'forensics:assignments'],
            ttl_minutes: ttlMinutes,
          },
          session.sessionId
        )
      } catch (err) {
        pushToast({
          title: 'Early Access Grant Rejected',
          description: err instanceof Error ? err.message : 'Unable to issue backend forensic grant.',
          tone: 'critical',
        })
        return
      }
    }
    const grantId = `GRT-${Date.now().toString().slice(-4)}`
    addForensicGrant({
      grantId,
      examId,
      incidentId: selected.incidentId,
      reason: grantReason.trim() || 'Authorized pre-release forensic inspection',
      expiresAt: new Date(Date.now() + ttlMinutes * 60_000).toISOString(),
      scopes: ['forensics:papers', 'forensics:bank', 'forensics:assignments'],
    })
    pushToast({
      title: `Forensic Grant Issued (${grantId})`,
      description: `Scoped access granted for ${selected.incidentId} (${ttlMinutes} min TTL).`,
      tone: 'success',
    })
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostSignal Incident Operations"
        subtitle="Manual incident reporting, terminal policy telemetry, and investigator dispatch."
        badge={<SimulatedBadge label="Simulated Incident Bus" />}
      />

      <EnforcementNotice
        title="GhostBrain Advisory Correlation (D047)"
        description="Incidents, security events, and review decisions connect via D047 routes (/incidents, /correlate, /reviews). Automated containment recommendations always remain advisory (executed: false) until an authorized human operator signs off."
      />

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-[#FFD60A]" />
              Manual Incident &amp; Policy Observation Reporting
            </CardTitle>
            <CardDescription>
              Log manual hall observations or OS/network policy events. Automated webcam/phone detection has been removed.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-2">
          <Select
            value={simType}
            onChange={(e) => setSimType(e.target.value as IncidentEventType)}
            className="w-80 text-xs"
          >
            {SIMULATED_EVENTS.map((ev) => (
              <option key={ev.type} value={ev.type}>
                {ev.label}
              </option>
            ))}
          </Select>
          <Button size="sm" variant="primary" onClick={handleSimulateEvent}>
            <Plus className="h-3.5 w-3.5" />
            Emit Simulated Incident
          </Button>
        </CardContent>
      </Card>

      <DataTable
        data={scopedIncidents}
        columns={columns}
        searchPlaceholder="Filter incidents by ID, centre, terminal, or event type..."
        onRowClick={(row) => setSelected(row)}
      />

      <Drawer
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? `${selected.incidentId} — ${selected.eventType}` : ''}
        subtitle={selected ? `${selected.centreId} · ${selected.hallId} · ${selected.terminalId}` : ''}
      >
        {selected && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-2 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3">
              <div>
                <span className="text-[var(--aegis-text-muted)]">External Device ID</span>
                <p className="font-mono-tech font-semibold">{selected.externalDeviceId}</p>
              </div>
              <div>
                <span className="text-[var(--aegis-text-muted)]">GPS Location</span>
                <p className="font-mono-tech font-semibold">{selected.gpsLocation}</p>
              </div>
              <div>
                <span className="text-[var(--aegis-text-muted)]">Detection Method</span>
                <p className="font-mono-tech">{selected.detectionMethod}</p>
              </div>
              <div>
                <span className="text-[var(--aegis-text-muted)]">Confidence</span>
                <p className="font-mono-tech">{selected.confidenceStatus}</p>
              </div>
            </div>

            <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3">
              <span className="text-[var(--aegis-text-muted)]">
                {isCentralAuthority ? 'Redacted Summary (Authority Scope)' : 'Available Evidence'}
              </span>
              <p className="mt-1 text-[var(--aegis-text-primary)]">
                {isCentralAuthority
                  ? `[REDACTED] Category: ${selected.eventType}. Original forensic evidence and detailed setter/paper hypotheses remain restricted to authorized Investigators.`
                  : selected.availableEvidence}
              </p>
            </div>

            {isCentralAuthority && (
              <div className="space-y-2 rounded-[6px] border border-[#FFD60A]/40 bg-[#FFD60A]/5 p-3">
                <p className="font-mono-tech text-[11px] font-semibold uppercase text-[#FFD60A]">
                  Grant Incident-Specific Early Forensic Access
                </p>
                <Input
                  value={grantReason}
                  onChange={(e) => setGrantReason(e.target.value)}
                  placeholder="Justification reason for pre-release investigator grant..."
                />
                <div className="flex items-center gap-2">
                  <Input
                    type="number"
                    value={grantTtl}
                    onChange={(e) => setGrantTtl(e.target.value)}
                    className="w-24 font-mono-tech"
                    aria-label="Grant TTL minutes"
                  />
                  <span className="text-[11px] text-[#A1A1AA]">minutes TTL</span>
                  <Button size="xs" variant="primary" onClick={handleIssueEarlyAccessGrant}>
                    Grant Early Access
                  </Button>
                </div>
              </div>
            )}

            {canManage && (
              <div className="space-y-3 rounded-[6px] border border-[var(--aegis-border)] p-3">
                <Input
                  value={noteInput}
                  onChange={(e) => setNoteInput(e.target.value)}
                  placeholder="Add review / custody note..."
                />
                <div className="flex flex-wrap gap-1.5">
                  <Button size="xs" variant="outline" onClick={() => handleUpdateStatus('acknowledged')}>
                    Acknowledge
                  </Button>
                  <Button size="xs" variant="danger" onClick={() => handleUpdateStatus('escalated')}>
                    Escalate
                  </Button>
                  <Button size="xs" variant="primary" onClick={() => handleUpdateStatus('resolved')}>
                    Resolve
                  </Button>
                  <Button
                    size="xs"
                    variant="ghost"
                    onClick={() => downloadJson(`incident-${selected.incidentId}.json`, selected)}
                  >
                    <Download className="h-3 w-3" />
                    Export Evidence
                  </Button>
                </div>
                <div className="border-t border-[var(--border-subtle)] pt-2.5">
                  <div className="mb-1.5 flex items-center justify-between text-[11px]">
                    <span className="font-mono-tech uppercase tracking-[0.06em] text-[var(--text-secondary)]">
                      GhostBrain Advisory Review (D047)
                    </span>
                    <span className="font-mono-tech text-[10px] text-[#FFD60A]">EXECUTED: FALSE</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Button
                      size="xs"
                      variant="primary"
                      onClick={() => handleGhostBrainReview('accepted')}
                    >
                      Accept Recommendation
                    </Button>
                    <Button
                      size="xs"
                      variant="outline"
                      onClick={() => handleGhostBrainReview('needs_more_evidence')}
                    >
                      Needs More Evidence
                    </Button>
                    <Button
                      size="xs"
                      variant="danger"
                      onClick={() => handleGhostBrainReview('rejected')}
                    >
                      Reject Recommendation
                    </Button>
                  </div>
                </div>
              </div>
            )}

            <div>
              <h4 className="mb-2 font-semibold">Chain of Custody History</h4>
              <div className="space-y-2">
                {selected.custodyHistory.map((entry, idx) => (
                  <div
                    key={idx}
                    className="rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-2.5"
                  >
                    <div className="flex justify-between text-[11px]">
                      <span className="font-semibold">{entry.action}</span>
                      <span className="font-mono-tech text-[var(--aegis-text-muted)]">
                        {formatTimestamp(entry.timestamp)}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-[var(--aegis-text-secondary)]">{entry.note}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  )
}
