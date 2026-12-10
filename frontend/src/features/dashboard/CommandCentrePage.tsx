import { useState } from 'react'
import { Calendar, ChevronRight, RefreshCw } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { ConnectionIndicator } from '@/components/shared/ConnectionIndicator'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { LifecycleStrip, type LifecycleStageItem } from '@/components/shared/LifecycleStrip'
import { MetricList } from '@/components/shared/MetricList'
import { ReleaseCountdown } from '@/components/shared/ReleaseCountdown'
import { StatusTag } from '@/components/shared/StatusTag'
import { TrusteeProgress } from '@/components/shared/TrusteeProgress'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { formatNumber, formatShortTime, formatTimestamp } from '@/lib/format'
import { getRuntimeConfig } from '@/services/config'
import { httpExamLifecycle } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'

export function CommandCentrePage() {
  const navigate = useNavigate()
  const examConfig = useAegisStore((s) => s.examConfig)
  const centres = useAegisStore((s) => s.centres)
  const questions = useAegisStore((s) => s.questions)
  const papers = useAegisStore((s) => s.papers)
  const fairness = useAegisStore((s) => s.fairnessReport)
  const releaseState = useAegisStore((s) => s.releaseState)
  const incidents = useAegisStore((s) => s.incidents)
  const auditEvents = useAegisStore((s) => s.auditEvents)
  const complianceChecks = useAegisStore((s) => s.complianceChecks)
  const pushToast = useAegisStore((s) => s.pushToast)
  const isLive = getRuntimeConfig().dataMode === 'live'

  const [backendStatus, setBackendStatus] = useState<'online' | 'simulated' | 'unavailable'>(
    isLive ? 'online' : 'simulated'
  )
  const [refreshing, setRefreshing] = useState(false)

  const onlineCentres = centres.filter((c) => c.connectivity === 'online').length
  const offlineCentres = centres.length - onlineCentres
  const selectedPapersCount = centres.filter((c) => Boolean(c.selectedPaperId)).length
  const approvedTrustees = releaseState.approvals.filter((a) => a.decision === 'approve').length
  const openIncidents = incidents.filter((i) => i.status !== 'resolved').length

  async function handleRefreshDashboard() {
    if (!isLive) {
      pushToast({ title: 'Mock operational metrics refreshed', tone: 'info' })
      return
    }
    setRefreshing(true)
    try {
      await httpExamLifecycle.getDashboard(examConfig.examId)
      setBackendStatus('online')
      pushToast({ title: 'Live dashboard synchronized', tone: 'success' })
    } catch {
      setBackendStatus('unavailable')
      pushToast({ title: 'Backend health/dashboard unreachable', tone: 'warning' })
    } finally {
      setRefreshing(false)
    }
  }

  const totalCompliance = complianceChecks.length
  const passedCompliance = complianceChecks.filter((c) => c.status === 'pass').length
  const nonPassCompliance = totalCompliance - passedCompliance
  const compliancePct = totalCompliance > 0 ? Math.round((passedCompliance / totalCompliance) * 100) : 0

  const lifecycleStages: LifecycleStageItem[] = [
    {
      number: '01',
      name: 'Question Bank',
      description: '3,000 items across 10 topics & 40 setters',
      meta: `${formatNumber(examConfig.targetQuestions)} items`,
      state: 'completed',
    },
    {
      number: '02',
      name: 'Paper Generation',
      description: 'GhostForge constraint-verified build',
      meta: `${formatNumber(examConfig.targetCandidatePapers)} papers`,
      state: 'completed',
    },
    {
      number: '03',
      name: 'Fairness Verification',
      description: 'Rasch expected-score spread ≤ 0.50',
      meta: `Spread ${fairness.observedMaxSpread.toFixed(3)}`,
      state: fairness.passed ? 'completed' : 'failed',
    },
    {
      number: '04',
      name: 'Centre Allocation',
      description: 'Disjoint 3-paper groups assigned per centre',
      meta: `${formatNumber(centres.length)} centres`,
      state: 'completed',
    },
    {
      number: '05',
      name: 'Blind Selection',
      description: 'Anonymous A / B / C selection at centres',
      meta: 'Finalized',
      state: 'completed',
    },
    {
      number: '06',
      name: 'Commitment',
      description: 'Signed Merkle root & inclusion proofs',
      meta: 'Root signed',
      state: 'completed',
    },
    {
      number: '07',
      name: 'Distribution',
      description: 'AES-256-GCM bound encrypted packages',
      meta: `${releaseState.releaseEvidence.distributed} sent`,
      state: 'completed',
    },
    {
      number: '08',
      name: 'Trustee Quorum',
      description: `Requires ${releaseState.quorumRequired} of ${releaseState.approvals.length} trustees`,
      meta: `${approvedTrustees}/${releaseState.quorumRequired} approved`,
      state: approvedTrustees >= releaseState.quorumRequired ? 'completed' : 'current',
    },
    {
      number: '09',
      name: 'Scheduled Release',
      description: 'Authoritative backend T-0 gate',
      meta: releaseState.released ? 'Unlocked' : 'Awaiting T',
      state: releaseState.released
        ? 'completed'
        : approvedTrustees >= releaseState.quorumRequired
          ? 'current'
          : 'pending',
    },
    {
      number: '10',
      name: 'Release Verification',
      description: 'Confirmed decryption vs token issuance',
      meta: `${releaseState.releaseEvidence.decryptionConfirmed} confirmed`,
      state: releaseState.releaseEvidence.decryptionConfirmed > 0 ? 'completed' : 'pending',
    },
  ]

  const completedStages = lifecycleStages.filter((s) => s.state === 'completed').length

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="sr-only">Overview</h1>
          <Select
            aria-label="Active Examination"
            value={examConfig.examId}
            onChange={(e) => {
              if (e.target.value !== examConfig.examId) {
                navigate('/examinations')
              }
            }}
            className="w-56 font-mono-tech text-xs"
          >
            <option value={examConfig.examId}>
              {examConfig.examId} · {examConfig.lifecycleState ?? 'DISTRIBUTED'}
            </option>
          </Select>
          <ConnectionIndicator label="Backend API" status={backendStatus} />
          <ConnectionIndicator
            label="Time Service"
            status={backendStatus === 'unavailable' ? 'unavailable' : backendStatus}
          />
        </div>
        <Button size="xs" variant="secondary" loading={refreshing} onClick={handleRefreshDashboard}>
          <RefreshCw className="h-3 w-3" />
          Refresh State
        </Button>
      </div>

      {/* Row 1: 64:36 Split matching reference */}
      <div className="grid gap-5 lg:grid-cols-[1.78fr_1fr]">
        {/* Left Main Release Panel */}
        <GlassPanel className="flex flex-col justify-between space-y-5">
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-mono-tech text-xs uppercase tracking-[0.1em] text-[#A1A1AA]">
                {examConfig.code} · {examConfig.title}
              </p>
              <StatusTag tone={releaseState.released ? 'active' : 'outline'}>
                {releaseState.released ? 'RELEASED' : 'SEALED'}
              </StatusTag>
            </div>

            <ReleaseCountdown
              scheduledReleaseAt={releaseState.scheduledReleaseAt}
              released={releaseState.released}
            />

            <p className="max-w-2xl text-sm text-[#E3E5E8]">
              Unlocks at <span className="font-mono-tech text-white">{formatTimestamp(releaseState.scheduledReleaseAt)}</span> once{' '}
              <strong className="text-white">{releaseState.quorumRequired} of {releaseState.approvals.length}</strong>{' '}
              trustees approve. Until then, no administrator or centre operator can open the paper.
            </p>
          </div>

          <TrusteeProgress
            approvals={releaseState.approvals}
            quorumRequired={releaseState.quorumRequired}
          />

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Button size="md" variant="primary" onClick={() => navigate('/release')}>
              Open Release Gate
            </Button>
            <Button size="md" variant="secondary" onClick={() => navigate('/centres')}>
              Inspect Centres ({centres.length})
            </Button>
            <span className="font-mono-tech text-xs text-[#A1A1AA]">
              Tokens issued: {releaseState.releaseEvidence.tokensIssued} · Confirmed decrypted:{' '}
              {releaseState.releaseEvidence.decryptionConfirmed}
            </span>
          </div>
        </GlassPanel>

        {/* Right Operational Metrics List */}
        <GlassPanel className="flex flex-col justify-between">
          <div>
            <p className="font-condensed mb-2 text-sm font-semibold uppercase tracking-[0.12em] text-[#FFD60A]">
              RIGHT NOW
            </p>
            <MetricList
              items={[
                {
                  label: 'Registered centres',
                  sublabel: `${onlineCentres} online · ${offlineCentres} offline`,
                  value: formatNumber(centres.length),
                  tone: 'white',
                },
                {
                  label: 'Questions in fixture/pool',
                  sublabel: `Target constraint: ${formatNumber(examConfig.targetQuestions)}`,
                  value: formatNumber(questions.length),
                  tone: 'white',
                },
                {
                  label: 'Candidate papers',
                  sublabel: `${selectedPapersCount} selected at centres`,
                  value: formatNumber(papers.length),
                  tone: 'white',
                },
                {
                  label: 'Active security incidents',
                  sublabel: `Fairness spread ${fairness.observedMaxSpread.toFixed(3)} ≤ ${fairness.maxPermittedSpread.toFixed(2)}`,
                  value: openIncidents,
                  tone: openIncidents > 0 ? 'yellow' : 'white',
                },
              ]}
            />
          </div>
          <p className="font-mono-tech mt-3 text-[11px] text-[#A1A1AA]">
            Release Evidence Pipeline · Unconfirmed: {releaseState.releaseEvidence.decryptionUnconfirmed} · Rejected:{' '}
            {releaseState.releaseEvidence.decryptionRejected}
          </p>
        </GlassPanel>
      </div>

      {/* Row 2: Full-Width Lifecycle Panel */}
      <GlassPanel className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-condensed text-base font-semibold tracking-tight text-white">
            Examination Security Lifecycle
          </h2>
          <span className="font-mono-tech text-xs text-[#A1A1AA]">
            {completedStages} of {lifecycleStages.length} complete
          </span>
        </div>
        <LifecycleStrip stages={lifecycleStages} />
      </GlassPanel>

      {/* Row 3: Compliance R01-R28, Recent Security Activity, Upcoming Release */}
      <div className="grid gap-5 lg:grid-cols-3">
        {/* Compliance R01-R28 */}
        <GlassPanel className="flex flex-col justify-between space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-condensed text-base font-semibold text-white">
              Compliance <span className="font-mono-tech text-xs text-[#A1A1AA]">(R01–R28)</span>
            </h2>
            <button
              type="button"
              onClick={() => navigate('/compliance')}
              className="inline-flex items-center gap-0.5 text-xs font-medium text-[#FFD60A] hover:underline cursor-pointer"
            >
              View Details <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="grid grid-cols-4 divide-x divide-white/15">
            <div className="pr-2">
              <DotMatrixNumber value={totalCompliance} size="lg" tone="yellow" />
              <p className="mt-1 text-xs text-[#A1A1AA]">Total Checks</p>
            </div>
            <div className="px-2">
              <DotMatrixNumber value={passedCompliance} size="lg" tone="yellow" />
              <p className="mt-1 text-xs text-[#A1A1AA]">Passed</p>
            </div>
            <div className="px-2">
              <DotMatrixNumber value={nonPassCompliance} size="lg" tone="white" />
              <p className="mt-1 text-xs text-[#A1A1AA]">Pending/Fail</p>
            </div>
            <div className="pl-2">
              <DotMatrixNumber value={`${compliancePct}%`} size="lg" tone="yellow" />
              <p className="mt-1 text-xs text-[#A1A1AA]">Measured</p>
            </div>
          </div>
        </GlassPanel>

        {/* Recent Security Activity */}
        <GlassPanel className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-condensed text-base font-semibold text-white">
              Recent Security Activity
            </h2>
            <button
              type="button"
              onClick={() => navigate('/audit')}
              className="inline-flex items-center gap-0.5 text-xs font-medium text-[#FFD60A] hover:underline cursor-pointer"
            >
              View All <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="divide-y divide-white/15">
            {auditEvents.slice(0, 3).map((ev) => (
              <div key={ev.eventId} className="flex items-center justify-between gap-3 py-2.5 first:pt-1 last:pb-1 text-xs">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="font-mono-tech shrink-0 text-[#A1A1AA]">
                    {formatShortTime(ev.timestamp)}
                  </span>
                  <span className="truncate text-[#E3E5E8]">{ev.detail}</span>
                </div>
                <StatusTag tone={ev.outcome === 'success' ? 'outline' : 'muted'}>
                  {ev.outcome.toUpperCase()}
                </StatusTag>
              </div>
            ))}
          </div>
        </GlassPanel>

        {/* Upcoming Scheduled Release */}
        <GlassPanel className="flex flex-col justify-between space-y-4">
          <h2 className="font-condensed text-base font-semibold text-white">
            Upcoming Scheduled Release
          </h2>
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] border border-white/25 bg-[#080809] text-[#FFD60A]">
                <Calendar className="h-4 w-4" />
              </div>
              <div className="text-xs">
                <p className="font-semibold text-[#FFD60A]">{examConfig.code}</p>
                <p className="font-mono-tech mt-0.5 text-white">
                  {formatTimestamp(releaseState.scheduledReleaseAt)}
                </p>
                <p className="mt-0.5 text-[#A1A1AA]">
                  Requires {releaseState.quorumRequired} of {releaseState.approvals.length} trustee approvals
                </p>
              </div>
            </div>
            <StatusTag tone="outline">
              {approvedTrustees}/{releaseState.quorumRequired} QUORUM
            </StatusTag>
          </div>
        </GlassPanel>
      </div>
    </div>
  )
}
