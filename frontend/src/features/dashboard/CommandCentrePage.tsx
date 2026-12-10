import { useMemo, useState } from 'react'
import { ArrowRight, CheckCircle2, Lock } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { ContextInspector } from '@/components/shared/ContextInspector'
import { PageHeader } from '@/components/shared/PageHeader'
import { StatusDot } from '@/components/shared/StatusDot'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { formatNumber, formatShortTime } from '@/lib/format'
import { useAegisStore } from '@/stores/aegisStore'

const LIFECYCLE_STAGES = [
  'Question Bank',
  'Generation',
  'Fairness',
  'Blind Selection',
  'Commitment',
  'Distribution',
  'Trustee Quorum',
  'Time Release',
  'Examination',
]

export function CommandCentrePage() {
  const navigate = useNavigate()
  const examConfig = useAegisStore((s) => s.examConfig)
  const centres = useAegisStore((s) => s.centres)
  const fairness = useAegisStore((s) => s.fairnessReport)
  const releaseState = useAegisStore((s) => s.releaseState)
  const incidents = useAegisStore((s) => s.incidents)
  const auditEvents = useAegisStore((s) => s.auditEvents)

  const [selectedCentreId, setSelectedCentreId] = useState<string | null>(
    centres[0]?.centreId ?? null
  )

  const onlineCentres = centres.filter((c) => c.connectivity === 'online').length
  const offlineCentres = centres.filter((c) => c.connectivity === 'offline').length
  const approvedTrustees = releaseState.approvals.filter((a) => a.decision === 'approve').length
  const openIncidents = incidents.filter((i) => i.status !== 'resolved').length
  const activeStageIndex = releaseState.released ? 8 : approvedTrustees >= 3 ? 7 : 6

  const selectedCentre = useMemo(
    () => centres.find((c) => c.centreId === selectedCentreId) ?? centres[0] ?? null,
    [centres, selectedCentreId]
  )

  return (
    <div className="space-y-4">
      <PageHeader
        title="Overview"
        subtitle={`${examConfig.title} · ${examConfig.code}`}
        actions={
          <Button size="sm" variant="primary" onClick={() => navigate('/release')}>
            <Lock className="h-3.5 w-3.5" />
            Release Gate
          </Button>
        }
      />

      {/* Horizontally divided summary strip */}
      <div className="grid grid-cols-2 divide-y divide-[var(--border)] rounded-[8px] border border-[var(--border)] bg-[var(--surface)] sm:grid-cols-4 sm:divide-x sm:divide-y-0">
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Examination Centres</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
            {formatNumber(centres.length)}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            {onlineCentres} online · {offlineCentres} offline
          </p>
        </div>
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Candidate Papers</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
            {formatNumber(examConfig.targetCandidatePapers)}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            {examConfig.papersPerCentre} per centre
          </p>
        </div>
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Fairness Spread</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
            {fairness.observedMaxSpread.toFixed(3)}
          </p>
          <p className="mt-0.5 text-xs text-[#4CAF80]">
            Limit {fairness.maxPermittedSpread.toFixed(2)} · {fairness.passed ? 'Passed' : 'Failed'}
          </p>
        </div>
        <div className="px-4 py-3">
          <p className="text-xs text-[var(--text-muted)]">Release Authorization</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
            {approvedTrustees}/{releaseState.quorumRequired}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            {releaseState.released ? 'Released' : 'Awaiting release'}
          </p>
        </div>
      </div>

      {/* Compact Examination Lifecycle Strip */}
      <div className="flex flex-wrap items-center gap-1.5 rounded-[8px] border border-[var(--border)] bg-[var(--surface)] px-3 py-2.5">
        {LIFECYCLE_STAGES.map((stage, idx) => {
          const isCurrent = idx === activeStageIndex
          const isDone = idx < activeStageIndex
          return (
            <div key={stage} className="flex items-center gap-1.5">
              <span
                className={`rounded-[4px] px-2 py-1 text-xs font-medium ${
                  isCurrent
                    ? 'bg-[#FF6B2B]/15 text-[#FF6B2B]'
                    : isDone
                      ? 'text-[var(--text-primary)]'
                      : 'text-[var(--text-muted)]'
                }`}
              >
                {stage}
              </span>
              {idx < LIFECYCLE_STAGES.length - 1 && (
                <ArrowRight className="h-3 w-3 text-[var(--text-muted)]" />
              )}
            </div>
          )
        })}
      </div>

      {/* Main Workspace + Right Contextual Inspector */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1 space-y-4">
          {/* Release Evidence 7-stage strip */}
          <div className="rounded-[8px] border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="mb-2.5 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Release Evidence Pipeline
              </h2>
              <span className="text-xs text-[var(--text-muted)]">
                Token issuance does not imply verified decryption
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4 lg:grid-cols-7">
              <div className="rounded-[6px] bg-[var(--surface-elevated)] px-2.5 py-2">
                <p className="text-[11px] text-[var(--text-muted)]">Assigned</p>
                <p className="font-semibold tabular-nums">{releaseState.releaseEvidence.assigned}</p>
              </div>
              <div className="rounded-[6px] bg-[var(--surface-elevated)] px-2.5 py-2">
                <p className="text-[11px] text-[var(--text-muted)]">Distributed</p>
                <p className="font-semibold tabular-nums">{releaseState.releaseEvidence.distributed}</p>
              </div>
              <div className="rounded-[6px] bg-[var(--surface-elevated)] px-2.5 py-2">
                <p className="text-[11px] text-[var(--text-muted)]">Tokens Issued</p>
                <p className="font-semibold tabular-nums">{releaseState.releaseEvidence.tokensIssued}</p>
              </div>
              <div className="rounded-[6px] bg-[var(--surface-elevated)] px-2.5 py-2">
                <p className="text-[11px] text-[var(--text-muted)]">Confirmed</p>
                <p className="font-semibold tabular-nums text-[#4CAF80]">
                  {releaseState.releaseEvidence.decryptionConfirmed}
                </p>
              </div>
              <div className="rounded-[6px] bg-[var(--surface-elevated)] px-2.5 py-2">
                <p className="text-[11px] text-[var(--text-muted)]">Unconfirmed</p>
                <p className="font-semibold tabular-nums text-[#E9AA52]">
                  {releaseState.releaseEvidence.decryptionUnconfirmed}
                </p>
              </div>
              <div className="rounded-[6px] bg-[var(--surface-elevated)] px-2.5 py-2">
                <p className="text-[11px] text-[var(--text-muted)]">Rejected</p>
                <p className="font-semibold tabular-nums text-[#EF6262]">
                  {releaseState.releaseEvidence.decryptionRejected}
                </p>
              </div>
              <div className="rounded-[6px] bg-[var(--surface-elevated)] px-2.5 py-2">
                <p className="text-[11px] text-[var(--text-muted)]">Started</p>
                <p className="font-semibold tabular-nums">
                  {releaseState.releaseEvidence.candidateSessionStarted}
                </p>
              </div>
            </div>
          </div>

          {/* Operational Centre Readiness Table */}
          <div className="overflow-hidden rounded-[8px] border border-[var(--border)] bg-[var(--surface)]">
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-4 py-3">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Centre Readiness ({centres.length})
              </h2>
              <Button size="xs" variant="ghost" onClick={() => navigate('/centres')}>
                View all
              </Button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13px]">
                <thead className="border-b border-[var(--border-subtle)] text-xs text-[var(--text-muted)]">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Centre</th>
                    <th className="px-4 py-2.5 font-medium">Region</th>
                    <th className="px-4 py-2.5 font-medium">Connectivity</th>
                    <th className="px-4 py-2.5 font-medium">Package</th>
                    <th className="px-4 py-2.5 font-medium text-right">Incidents</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {centres.slice(0, 8).map((c) => {
                    const isSelected = c.centreId === selectedCentre?.centreId
                    return (
                      <tr
                        key={c.centreId}
                        onClick={() => setSelectedCentreId(c.centreId)}
                        className={`cursor-pointer transition-colors ${
                          isSelected
                            ? 'bg-[var(--surface-selected)]'
                            : 'hover:bg-[var(--surface-hover)]'
                        }`}
                      >
                        <td className="px-4 py-2.5 font-medium text-[var(--text-primary)]">
                          <div>{c.name}</div>
                          <div className="font-mono-tech text-[11px] text-[var(--text-muted)]">
                            {c.centreId}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 text-[var(--text-secondary)]">{c.region}</td>
                        <td className="px-4 py-2.5">
                          <StatusDot
                            tone={
                              c.connectivity === 'online'
                                ? 'success'
                                : c.connectivity === 'degraded'
                                  ? 'warning'
                                  : 'neutral'
                            }
                            label={c.connectivity}
                          />
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge tone={c.releaseReady ? 'success' : 'warning'}>
                            {c.releaseReady ? 'Ready' : 'Pending'}
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-[var(--text-secondary)]">
                          {c.incidentCount}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        {/* Right Contextual Inspector */}
        {selectedCentre && (
          <ContextInspector
            title={selectedCentre.name}
            subtitle={`${selectedCentre.centreId} · ${selectedCentre.region}`}
            open={true}
            footer={
              <div className="flex gap-2">
                <Button size="xs" variant="primary" onClick={() => navigate('/centres')}>
                  Inspect Centre
                </Button>
                <Button size="xs" variant="outline" onClick={() => navigate('/incidents')}>
                  Incidents ({openIncidents})
                </Button>
              </div>
            }
          >
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs text-[var(--text-muted)]">Connectivity</span>
                <StatusDot
                  tone={selectedCentre.connectivity === 'online' ? 'success' : 'warning'}
                  label={selectedCentre.connectivity}
                />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-[var(--text-muted)]">Release Readiness</span>
                <span className="inline-flex items-center gap-1 text-xs text-[#4CAF80]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {selectedCentre.releaseReady ? 'Ready' : 'Pending'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs text-[var(--text-muted)]">Registered Terminals</span>
                <span className="tabular-nums text-xs">{selectedCentre.registeredTerminals}</span>
              </div>
            </div>

            <div className="border-t border-[var(--border-subtle)] pt-3">
              <p className="mb-2 text-xs font-medium text-[var(--text-primary)]">Recent Activity</p>
              <div className="space-y-2">
                {auditEvents.slice(0, 4).map((ev) => (
                  <div key={ev.eventId} className="text-xs">
                    <div className="flex items-center justify-between text-[var(--text-secondary)]">
                      <span className="font-medium">{ev.action}</span>
                      <span className="text-[11px] text-[var(--text-muted)]">
                        {formatShortTime(ev.timestamp)}
                      </span>
                    </div>
                    <p className="truncate text-[11px] text-[var(--text-muted)]">{ev.detail}</p>
                  </div>
                ))}
              </div>
            </div>
          </ContextInspector>
        )}
      </div>
    </div>
  )
}
