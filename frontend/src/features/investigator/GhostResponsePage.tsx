import { useState } from 'react'
import { CheckCircle2, HelpCircle, ShieldAlert, XCircle } from 'lucide-react'
import { AuditTimeline, type TimelineEntry } from '@/components/shared/AuditTimeline'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { httpExamLifecycle } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'

interface AdvisoryRecommendation {
  recId: string
  incidentId: string
  recommendedAction: string
  rationale: string
  supportingEvidence: string
  priority: 'HIGH' | 'MEDIUM'
  potentiallyAffectedCentres: string[]
  recoveryAlternative: string
  fairnessNote: string
}

const ADVISORY_RECOMMENDATIONS: AdvisoryRecommendation[] = [
  {
    recId: 'REC-2026-01',
    incidentId: 'INC-2026-0091',
    recommendedAction: 'Place affected Bengaluru Centre C001 slot P0002 under forensic audit hold for post-window review.',
    rationale: 'Heuristic overlap observed across 18 matched items + 2 decoys from LK-0001.',
    supportingEvidence: 'EVD-0001 (SHA-256 verified) · Leaf hash verified on C001',
    priority: 'HIGH',
    potentiallyAffectedCentres: ['C001'],
    recoveryAlternative: 'Retain standby centre paper pool only through separately authorized M1 contingency ceremony.',
    fairnessNote: 'Reserve paper pool maintains Rasch spread <= 0.42 (within 0.50 limit).',
  },
]

export function GhostResponsePage() {
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const incidents = useAegisStore((s) => s.incidents)
  const pushToast = useAegisStore((s) => s.pushToast)
  const isLive = getRuntimeConfig().dataMode === 'live'

  const [comment, setComment] = useState('')
  const [reviewHistory, setReviewHistory] = useState<TimelineEntry[]>([])
  const [submitting, setSubmitting] = useState(false)

  async function recordReview(
    rec: AdvisoryRecommendation,
    decision: 'accepted' | 'rejected' | 'needs_more_evidence'
  ) {
    if (!session) return
    setSubmitting(true)
    try {
      const reviewNote =
        comment.trim() || `GhostResponse advisory decision (${decision}) for ${rec.recId}`
      if (isLive) {
        await httpExamLifecycle.submitIncidentReview(
          examConfig.examId,
          rec.incidentId,
          {
            decision,
            idempotency_key: `resp-${rec.recId}-${Date.now()}`,
            comment: reviewNote,
          },
          session.sessionId
        )
      } else {
        await getServices().incidents.updateIncidentStatus(
          session,
          rec.incidentId,
          decision === 'accepted'
            ? 'investigating'
            : decision === 'needs_more_evidence'
              ? 'acknowledged'
              : 'resolved',
          `[ADVISORY NOT EXECUTED · ${decision}] ${reviewNote}`
        )
      }
      const entry: TimelineEntry = {
        id: `${rec.recId}-${Date.now()}`,
        timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        category: `review:${decision}`,
        summary: `${rec.recId}: ${reviewNote} (ADVISORY — NOT EXECUTED)`,
        provenance: `${session.user.displayName} (${session.user.username})`,
        reference: rec.incidentId,
        verificationStatus: 'verified',
      }
      setReviewHistory((prev) => [entry, ...prev])
      setComment('')
      pushToast({
        title: `Advisory Decision Recorded (${decision})`,
        description: 'Human review recorded; no automatic paper revocation or cancellation executed.',
        tone: 'success',
      })
    } catch (err) {
      pushToast({
        title: 'Review Submission Rejected',
        description: err instanceof Error ? err.message : 'Unable to record GhostBrain review.',
        tone: 'critical',
      })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostResponse — Advisory Recommendations"
        subtitle="Human-gated incident review (POST /incidents/{id}/reviews). Recommendations remain non-executing advisories."
        badge={<SimulatedBadge label={isLive ? 'GhostBrain D047 Live' : 'Mock GhostBrain Advisory'} />}
      />

      <EnforcementNotice
        title="ADVISORY — NOT EXECUTED"
        description="Accepting a GhostResponse recommendation logs human review ONLY (executed: false). Automatic exam cancellation, paper revocation, centre reassignment, or release never run from the frontend."
      />

      <div className="space-y-4">
        {ADVISORY_RECOMMENDATIONS.map((rec) => {
          const linkedIncident = incidents.find((i) => i.incidentId === rec.incidentId)
          return (
            <GlassPanel key={rec.recId} className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono-tech text-xs font-semibold text-[#FFD60A]">
                      {rec.recId} · {rec.incidentId}
                    </span>
                    <StatusTag tone="active">ADVISORY — NOT EXECUTED</StatusTag>
                    <StatusTag tone={rec.priority === 'HIGH' ? 'danger' : 'outline'}>
                      PRIORITY: {rec.priority}
                    </StatusTag>
                    {linkedIncident && (
                      <StatusTag tone="outline">INCIDENT: {linkedIncident.status.toUpperCase()}</StatusTag>
                    )}
                  </div>
                  <h2 className="text-base font-semibold text-white">{rec.recommendedAction}</h2>
                </div>
              </div>

              <div className="grid gap-3 text-xs md:grid-cols-2">
                <div className="rounded-[8px] border border-white/15 bg-[#080809] p-3 space-y-1.5">
                  <p className="font-mono-tech text-[10px] uppercase text-[#A1A1AA]">Rationale &amp; Evidence</p>
                  <p className="text-[#E3E5E8]">{rec.rationale}</p>
                  <p className="font-mono-tech text-[11px] text-[#FFD60A]">{rec.supportingEvidence}</p>
                  <p className="text-[#A1A1AA]">
                    Potentially affected centres (unproven exposure): {rec.potentiallyAffectedCentres.join(', ')}
                  </p>
                </div>

                <div className="rounded-[8px] border border-white/15 bg-[#080809] p-3 space-y-1.5">
                  <p className="font-mono-tech text-[10px] uppercase text-[#A1A1AA]">
                    Recovery Alternative &amp; Fairness Constraint
                  </p>
                  <p className="text-[#E3E5E8]">{rec.recoveryAlternative}</p>
                  <p className="font-mono-tech text-[11px] text-[#A1A1AA]">{rec.fairnessNote}</p>
                  <p className="flex items-center gap-1.5 text-[11px] text-white">
                    <ShieldAlert className="h-3.5 w-3.5 text-[#FFD60A]" />
                    Requires multi-party backend authorization outside GhostResponse UI.
                  </p>
                </div>
              </div>

              <div className="space-y-3 border-t border-white/15 pt-3">
                <Input
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder="Enter mandatory reviewer rationale / comment..."
                />
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="primary"
                    loading={submitting}
                    onClick={() => recordReview(rec, 'accepted')}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Accept Recommendation (accepted)
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={submitting}
                    onClick={() => recordReview(rec, 'needs_more_evidence')}
                  >
                    <HelpCircle className="h-3.5 w-3.5" />
                    Request More Evidence (needs_more_evidence)
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    loading={submitting}
                    onClick={() => recordReview(rec, 'rejected')}
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject Recommendation (rejected)
                  </Button>
                </div>
              </div>
            </GlassPanel>
          )
        })}
      </div>

      <AuditTimeline title="Human Review Decision History" entries={reviewHistory} />
    </div>
  )
}
