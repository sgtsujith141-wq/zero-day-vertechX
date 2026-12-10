import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  Cpu,
  KeyRound,
  Lock,
  Scale,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusDot } from '@/components/shared/StatusDot'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { formatNumber, formatShortTime } from '@/lib/format'
import { useAegisStore } from '@/stores/aegisStore'

const LIFECYCLE_STAGES = [
  'Question Bank',
  'Paper Generation',
  'Fairness Check',
  'Blind Selection',
  'Commitment',
  'Encryption',
  'Distribution',
  'Trustee Quorum',
  'Scheduled Release',
  'Examination',
  'Investigation',
]

export function CommandCentrePage() {
  const navigate = useNavigate()
  const examConfig = useAegisStore((s) => s.examConfig)
  const topicRequirements = useAegisStore((s) => s.topicRequirements)
  const centres = useAegisStore((s) => s.centres)
  const fairness = useAegisStore((s) => s.fairnessReport)
  const releaseState = useAegisStore((s) => s.releaseState)
  const incidents = useAegisStore((s) => s.incidents)
  const auditEvents = useAegisStore((s) => s.auditEvents)

  const currentBankTotal = topicRequirements.reduce((acc, t) => acc + t.currentBankQuestions, 0)
  const readyCentres = centres.filter((c) => c.releaseReady).length
  const approvedTrustees = releaseState.approvals.filter((a) => a.decision === 'approve').length
  const openIncidents = incidents.filter((i) => i.status === 'open').length

  const activeStageIdx = releaseState.released ? 9 : approvedTrustees >= releaseState.quorumRequired ? 8 : 7

  return (
    <div className="space-y-5">
      <PageHeader
        title="Examination Command Centre"
        subtitle={`${examConfig.title} · Exam ID: ${examConfig.examId}`}
        badge={<SimulatedBadge label="Targets vs Synthetic State" />}
        actions={
          <>
            <Button size="sm" variant="outline" onClick={() => navigate('/ghostforge')}>
              <Cpu className="h-3.5 w-3.5" />
              GhostForge
            </Button>
            <Button size="sm" variant="outline" onClick={() => navigate('/fairness')}>
              <Scale className="h-3.5 w-3.5" />
              Fairness
            </Button>
            <Button size="sm" variant="primary" onClick={() => navigate('/release')}>
              <Lock className="h-3.5 w-3.5" />
              Release Control
            </Button>
          </>
        }
      />

      {/* 11-stage Lifecycle Strip */}
      <Card>
        <CardHeader>
          <CardTitle>End-to-End Examination Lifecycle</CardTitle>
          <span className="font-mono-tech text-xs text-[#2DD4BF]">
            Stage {activeStageIdx + 1}/11 · {LIFECYCLE_STAGES[activeStageIdx]}
          </span>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-11">
            {LIFECYCLE_STAGES.map((stage, idx) => {
              const done = idx < activeStageIdx
              const current = idx === activeStageIdx
              return (
                <div
                  key={stage}
                  className={`rounded-[5px] border px-2 py-2 text-center text-[11px] ${
                    current
                      ? 'border-[#2DD4BF]/60 bg-[#2DD4BF]/12 font-semibold text-[#2DD4BF]'
                      : done
                        ? 'border-[#22C55E]/30 bg-[#22C55E]/8 text-[var(--aegis-text-primary)]'
                        : 'border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] text-[var(--aegis-text-muted)]'
                  }`}
                >
                  <div className="font-mono-tech text-[10px] opacity-70">{String(idx + 1).padStart(2, '0')}</div>
                  <div className="mt-0.5 truncate">{stage}</div>
                </div>
              )
            })}
          </div>
        </CardContent>
      </Card>

      {/* Primary KPI Grid (Targets vs Measured) */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile
          label="Question Bank Capacity"
          value={formatNumber(currentBankTotal)}
          target={formatNumber(examConfig.targetQuestions)}
          meta={`${examConfig.targetTopics} topics · ${examConfig.targetSetters} setters`}
          tone="accent"
          icon={<Cpu className="h-4 w-4" />}
        />
        <MetricTile
          label="Candidate Papers"
          value={formatNumber(examConfig.targetCandidatePapers)}
          target={`${examConfig.papersPerCentre}/centre`}
          meta={`${examConfig.questionsPerPaper} Qs/paper · max ${examConfig.maxQuestionsPerSetter}/setter`}
          tone="intel"
          icon={<Activity className="h-4 w-4" />}
        />
        <MetricTile
          label="Centre Readiness"
          value={`${readyCentres} / ${centres.length}`}
          target={formatNumber(examConfig.targetCentres)}
          meta={`${centres.length - readyCentres} offline/degraded nodes`}
          tone={readyCentres > 470 ? 'success' : 'warning'}
          icon={<Building2 className="h-4 w-4" />}
        />
        <MetricTile
          label="Fairness Spread (Rasch)"
          value={fairness.observedMaxSpread.toFixed(2)}
          target={`≤ ${fairness.maxPermittedSpread.toFixed(2)}`}
          meta={fairness.passed ? 'Within permitted threshold' : 'Threshold exceeded'}
          tone={fairness.passed ? 'success' : 'critical'}
          icon={<Scale className="h-4 w-4" />}
        />
      </div>

      {/* Second Row: Quorum, Release, Incidents, Quick Actions */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-[#38BDF8]" />
              Trustee Quorum & Release
            </CardTitle>
            <Badge tone={approvedTrustees >= releaseState.quorumRequired ? 'success' : 'warning'}>
              {approvedTrustees} / {releaseState.quorumRequired} Required
            </Badge>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {releaseState.approvals.map((a) => (
              <div
                key={a.trusteeId}
                className="flex items-center justify-between rounded-[5px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-1.5"
              >
                <span className="truncate text-[var(--aegis-text-primary)]">{a.trusteeName}</span>
                <Badge
                  tone={
                    a.decision === 'approve'
                      ? 'success'
                      : a.decision === 'reject'
                        ? 'critical'
                        : 'neutral'
                  }
                >
                  {a.decision === 'approve'
                    ? 'APPROVED'
                    : a.decision === 'reject'
                      ? 'REJECTED'
                      : 'PENDING'}
                </Badge>
              </div>
            ))}
            <Button size="sm" variant="outline" className="w-full" onClick={() => navigate('/release')}>
              Open Release & Package Registry
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-[#F59E0B]" />
              Security & Compliance Pulse
            </CardTitle>
            <StatusDot tone={openIncidents > 0 ? 'warning' : 'success'} label={`${openIncidents} Open`} />
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex items-center justify-between rounded-[5px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2">
              <span>Release Status</span>
              <Badge tone={releaseState.released ? 'success' : 'warning'}>
                {releaseState.released ? 'RELEASED (MOCK)' : 'LOCKED'}
              </Badge>
            </div>
            <div className="rounded-[5px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2 space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-[var(--aegis-text-secondary)]">Release Evidence (D031)</span>
                <span className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
                  Issued ≠ Decrypted
                </span>
              </div>
              <div className="grid grid-cols-2 gap-1.5 font-mono-tech text-[11px] sm:grid-cols-4">
                <span>Assigned: {releaseState.releaseEvidence.assigned}</span>
                <span>Distributed: {releaseState.releaseEvidence.distributed}</span>
                <span>Tokens Issued: {releaseState.releaseEvidence.tokensIssued}</span>
                <span className="text-[#4ADE80]">
                  Confirmed: {releaseState.releaseEvidence.decryptionConfirmed}
                </span>
                <span className="text-[#FBBF24]">
                  Unconfirmed: {releaseState.releaseEvidence.decryptionUnconfirmed}
                </span>
                <span className="text-[#F87171]">
                  Rejected: {releaseState.releaseEvidence.decryptionRejected}
                </span>
                <span>Sessions Started: {releaseState.releaseEvidence.candidateSessionStarted}</span>
              </div>
            </div>
            <div className="flex items-center justify-between rounded-[5px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2">
              <span>System Health (Mock Bus)</span>
              <span className="inline-flex items-center gap-1.5 text-[#4ADE80]">
                <CheckCircle2 className="h-3.5 w-3.5" /> Operational
              </span>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" className="flex-1" onClick={() => navigate('/incidents')}>
                Incidents ({incidents.length})
              </Button>
              <Button size="sm" variant="outline" className="flex-1" onClick={() => navigate('/centres')}>
                500 Centres
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Audit Activity</CardTitle>
            <CardDescription>Live in-memory mock chain</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {auditEvents.slice(0, 5).map((ev) => (
              <div
                key={ev.eventId}
                className="flex items-start justify-between gap-2 border-b border-[var(--aegis-border)] pb-2 text-xs last:border-0 last:pb-0"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-[var(--aegis-text-primary)]">{ev.action}</p>
                  <p className="truncate text-[11px] text-[var(--aegis-text-secondary)]">{ev.detail}</p>
                </div>
                <span className="font-mono-tech shrink-0 text-[10px] text-[var(--aegis-text-muted)]">
                  {formatShortTime(ev.timestamp)}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
