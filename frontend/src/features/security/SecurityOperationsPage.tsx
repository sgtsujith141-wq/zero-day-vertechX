import { useState } from 'react'
import { Activity, AlertTriangle, Award, FileSearch, Lock, Shield, ShieldCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { ContextInspector } from '@/components/shared/ContextInspector'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { FullScreenLockdown } from '@/features/student/FullScreenLockdown'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

export function SecurityOperationsPage() {
  const navigate = useNavigate()
  const session = useAegisStore((s) => s.session)
  const incidents = useAegisStore((s) => s.incidents)
  const forensicReports = useAegisStore((s) => s.forensicReports)
  const evidenceRecords = useAegisStore((s) => s.evidenceRecords)
  const auditEvents = useAegisStore((s) => s.auditEvents)
  const complianceChecks = useAegisStore((s) => s.complianceChecks)
  const operatorToken = useAegisStore((s) => s.operatorToken)
  const runtime = getRuntimeConfig()

  const [containmentPreview, setContainmentPreview] = useState(false)
  const openIncidents = incidents.filter((i) => i.status !== 'resolved')
  const passedCompliance = complianceChecks.filter((c) => c.status === 'pass').length
  const capabilities = session?.user.securityCapabilities ?? ['forensics', 'audit', 'operations']

  return (
    <div className="space-y-4">
      {containmentPreview && (
        <FullScreenLockdown
          sessionRef="PAP-VIEW-2026-001"
          answeredCount={0}
          incidentId={openIncidents[0]?.incidentId ?? 'INC-2026-0091'}
          reason="Authorized GhostKill containment demonstration for protected paper viewing."
          onRequestAssistance={() => setContainmentPreview(false)}
          onSignOut={() => setContainmentPreview(false)}
        />
      )}

      <PageHeader
        title="Investigator Operations Overview"
        subtitle="Unified Investigator workspace spanning Evidence Vault, GhostTrace, GhostBrain, GhostResponse Advisory, Integrity, and Diagnostics."
        actions={
          <Button size="sm" variant="outline" onClick={() => setContainmentPreview(true)}>
            <Lock className="h-3.5 w-3.5" />
            GhostKill Containment
          </Button>
        }
      />

      {/* Compact operational strip */}
      <div className="grid grid-cols-2 divide-y divide-[var(--border)] rounded-[8px] border border-[var(--border)] bg-[var(--surface)] sm:grid-cols-4 sm:divide-x sm:divide-y-0">
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Open Incidents</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
            {openIncidents.length}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            GhostBrain D047 · Advisory (executed: false)
          </p>
        </div>
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Investigations</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
            {forensicReports.length}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            {evidenceRecords.length} evidence items vaulted
          </p>
        </div>
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Assurance &amp; Audit</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
            {auditEvents.length}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            {passedCompliance}/{complianceChecks.length} compliance checks passed
          </p>
        </div>
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Data Plane</p>
          <p className="mt-1 text-2xl font-semibold text-[var(--text-primary)]">
            {runtime.dataMode.toUpperCase()}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            Operator bridge: {operatorToken ? 'Loaded' : 'Not set'}
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1 space-y-4">
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded-[8px] border border-[var(--border)] bg-[var(--surface)] p-4 space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <FileSearch className="h-4 w-4 text-[#FFD60A]" />
                Investigation
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                Leak attribution, evidence custody, and manual incident escalation.
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                <Button size="xs" variant="secondary" onClick={() => navigate('/investigator/evidence')}>
                  Evidence Vault
                </Button>
                <Button size="xs" variant="secondary" onClick={() => navigate('/ghosttrace')}>
                  GhostTrace
                </Button>
                <Button size="xs" variant="secondary" onClick={() => navigate('/incidents')}>
                  GhostBrain
                </Button>
                <Button size="xs" variant="secondary" onClick={() => navigate('/investigator/response')}>
                  GhostResponse
                </Button>
              </div>
            </div>

            <div className="rounded-[8px] border border-[var(--border)] bg-[var(--surface)] p-4 space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <ShieldCheck className="h-4 w-4 text-[#FFD60A]" />
                Security Assurance
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                Hash-chain log verification, checkpoints, and R01–R28 compliance.
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                <Button size="xs" variant="secondary" onClick={() => navigate('/audit')}>
                  Audit Trail
                </Button>
                <Button size="xs" variant="secondary" onClick={() => navigate('/compliance')}>
                  Compliance
                </Button>
              </div>
            </div>

            <div className="rounded-[8px] border border-[var(--border)] bg-[var(--surface)] p-4 space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Activity className="h-4 w-4 text-[#FFD60A]" />
                Infrastructure
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                Centre connectivity, backend endpoints, and local operator bridge.
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                <Button size="xs" variant="secondary" onClick={() => navigate('/diagnostics')}>
                  System Health
                </Button>
                <Button size="xs" variant="secondary" onClick={() => navigate('/centres')}>
                  Connectivity
                </Button>
              </div>
            </div>
          </div>

          <div className="rounded-[8px] border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="mb-2 text-sm font-semibold text-[var(--text-primary)]">
              Secondary Authorized Controls
            </h2>
            <p className="mb-3 text-xs text-[var(--text-muted)]">
              Protected rendering, empirical photography tests, and session-specific forensic watermark inspection.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button size="xs" variant="outline" onClick={() => navigate('/ghostmark')}>
                <Shield className="h-3.5 w-3.5" />
                GhostMark Watermarking
              </Button>
              <Button size="xs" variant="outline" onClick={() => navigate('/ghostoptics')}>
                <Award className="h-3.5 w-3.5" />
                GhostOptics Lab
              </Button>
            </div>
          </div>
        </div>

        <ContextInspector
          title="Security Operations Scope"
          subtitle={session?.user.displayName ?? 'Unified Workspace'}
          open={true}
        >
          <div className="space-y-3 text-xs">
            <div>
              <p className="mb-1.5 text-[var(--text-muted)]">Active UI Capabilities</p>
              <div className="flex flex-wrap gap-1.5">
                {capabilities.map((cap) => (
                  <Badge key={cap} tone="accent" mono>
                    {cap}
                  </Badge>
                ))}
              </div>
            </div>
            <p className="text-[var(--text-muted)]">
              Production enforcement keeps forensic investigator, security auditor, and operator bearer tokens separated server-side.
            </p>
            <div className="border-t border-[var(--border-subtle)] pt-3">
              <p className="mb-1.5 font-medium text-[var(--text-primary)]">
                Priority Open Incidents
              </p>
              {openIncidents.slice(0, 3).map((inc) => (
                <div key={inc.incidentId} className="mb-2 flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#FFD60A]" />
                  <div>
                    <p className="font-mono-tech text-[11px]">{inc.incidentId}</p>
                    <p className="text-[11px] text-[var(--text-muted)]">
                      {inc.centreId} · {inc.eventType}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </ContextInspector>
      </div>
    </div>
  )
}
