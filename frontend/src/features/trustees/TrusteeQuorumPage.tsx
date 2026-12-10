import { useEffect, useState } from 'react'
import { CheckCircle2, KeyRound, ShieldAlert, XCircle } from 'lucide-react'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { ReauthModal } from '@/features/auth/ReauthModal'
import { formatTimestamp } from '@/lib/format'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

export function TrusteeQuorumPage() {
  const session = useAegisStore((s) => s.session)
  const releaseState = useAegisStore((s) => s.releaseState)
  const fairness = useAegisStore((s) => s.fairnessReport)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [comment, setComment] = useState('')
  const [pendingDecision, setPendingDecision] = useState<'approve' | 'reject' | null>(null)
  const [loading, setLoading] = useState(false)
  const [timeGateSatisfied, setTimeGateSatisfied] = useState(false)

  useEffect(() => {
    const check = () =>
      setTimeGateSatisfied(Date.now() >= new Date(releaseState.scheduledReleaseAt).getTime())
    check()
    const id = window.setInterval(check, 5000)
    return () => window.clearInterval(id)
  }, [releaseState.scheduledReleaseAt])

  const approvedCount = releaseState.approvals.filter((a) => a.decision === 'approve').length
  const myApproval = releaseState.approvals.find(
    (a) =>
      a.trusteeUserId === session?.user.id || a.trusteeId === session?.user.assignedTrusteeNumber
  )

  async function executeDecision(decision: 'approve' | 'reject') {
    if (!session) return
    setLoading(true)
    try {
      await getServices().trustee.castDecision(session, decision, comment || undefined)
      pushToast({
        title: `Trustee decision recorded: ${decision.toUpperCase()}`,
        tone: decision === 'approve' ? 'success' : 'warning',
      })
      setComment('')
    } catch (err) {
      pushToast({
        title: 'Decision failed',
        description: err instanceof Error ? err.message : 'Error',
        tone: 'critical',
      })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Trustee Quorum & Release Authorization"
        subtitle={`Exam ${releaseState.examId} · 3-of-5 Threshold Ceremony`}
        badge={<SimulatedBadge label="Simulated Key Custody" />}
      />

      <EnforcementNotice
        title="Trustee Governance Rules"
        description="No single trustee can release a paper or bypass the scheduled release window. Other trustees' confidential share material is never exposed in the frontend."
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <MetricTile
          label="Quorum Progress"
          value={`${approvedCount} / ${releaseState.quorumRequired}`}
          target="5 Trustees"
          tone={approvedCount >= releaseState.quorumRequired ? 'success' : 'warning'}
          icon={<KeyRound className="h-4 w-4" />}
        />
        <MetricTile
          label="Fairness Spread"
          value={fairness.observedMaxSpread.toFixed(2)}
          target={`≤ ${fairness.maxPermittedSpread.toFixed(2)}`}
          tone={fairness.passed ? 'success' : 'critical'}
        />
        <MetricTile
          label="Scheduled Release"
          value={new Date(releaseState.scheduledReleaseAt).toLocaleTimeString()}
          meta={releaseState.released ? 'Released' : 'Awaiting release execution'}
          tone="intel"
        />
      </div>

      {myApproval && (
        <Card className="border-[#FF6B2B]/30">
          <CardHeader>
            <div>
              <CardTitle>
                Your Pending Authorization (Trustee #{myApproval.trusteeId} — {myApproval.trusteeName})
              </CardTitle>
              <CardDescription>
                Share Commitment Ref: <span className="font-mono-tech">{myApproval.shareCommitmentRef}</span>
              </CardDescription>
            </div>
            <Badge
              tone={
                myApproval.decision === 'approve'
                  ? 'success'
                  : myApproval.decision === 'reject'
                    ? 'critical'
                    : 'warning'
              }
            >
              {myApproval.decision.toUpperCase()}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3">
            <Input
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Optional ceremony verification note..."
            />
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="primary"
                loading={loading}
                onClick={() => setPendingDecision('approve')}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Approve Release Commitment
              </Button>
              <Button
                size="sm"
                variant="danger"
                loading={loading}
                onClick={() => setPendingDecision('reject')}
              >
                <XCircle className="h-3.5 w-3.5" />
                Reject Release
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* 5-Trustee Threshold Visualization */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>3-of-5 Threshold Authorization Graph</CardTitle>
            <CardDescription>
              Quorum alone never unlocks release; scheduled release window must also be satisfied.
            </CardDescription>
          </div>
          <Badge tone={approvedCount >= releaseState.quorumRequired ? 'success' : 'warning'}>
            {approvedCount >= releaseState.quorumRequired ? 'QUORUM REACHED' : 'AWAITING QUORUM'}
          </Badge>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 md:grid-cols-[1fr_auto_220px] items-center">
            <div className="grid grid-cols-5 gap-2">
              {releaseState.approvals.map((a) => (
                <div
                  key={a.trusteeId}
                  className={`rounded-[6px] border p-2.5 text-center text-xs ${
                    a.decision === 'approve'
                      ? 'border-[#22C55E]/50 bg-[#22C55E]/10'
                      : a.decision === 'reject'
                        ? 'border-[#EF4444]/50 bg-[#EF4444]/10'
                        : 'border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)]'
                  }`}
                >
                  <div className="font-mono-tech text-[11px] font-semibold">T{a.trusteeId}</div>
                  <div className="mt-1 truncate text-[10px] text-[var(--aegis-text-secondary)]">
                    {a.decision === 'approve'
                      ? 'Approved'
                      : a.decision === 'reject'
                        ? 'Rejected'
                        : 'Pending'}
                  </div>
                </div>
              ))}
            </div>
            <div className="hidden text-center font-mono-tech text-xs text-[var(--aegis-text-muted)] md:block">
              ──▶
            </div>
            <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 text-xs">
              <p className="font-semibold">Release Gate</p>
              <p className="mt-1 text-[11px] text-[var(--aegis-text-secondary)]">
                Quorum: {approvedCount}/{releaseState.quorumRequired}
              </p>
              <p className="text-[11px] text-[var(--aegis-text-secondary)]">
                Time Gate: {timeGateSatisfied ? 'Satisfied' : 'Not Satisfied'}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>5-Trustee Quorum Board</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {releaseState.approvals.map((a) => (
            <div
              key={a.trusteeId}
              className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3.5 py-2.5 text-xs"
            >
              <div>
                <p className="font-semibold text-[var(--aegis-text-primary)]">
                  Trustee #{a.trusteeId} — {a.trusteeName}
                </p>
                <p className="text-[11px] text-[var(--aegis-text-secondary)]">
                  {a.organization} · <span className="font-mono-tech">{a.shareCommitmentRef}</span>
                </p>
                {a.comment && <p className="mt-1 text-[11px] text-[var(--aegis-text-muted)]">“{a.comment}”</p>}
              </div>
              <div className="text-right">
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
                {a.decidedAt && (
                  <p className="mt-1 font-mono-tech text-[10px] text-[var(--aegis-text-muted)]">
                    {formatTimestamp(a.decidedAt)}
                  </p>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <div className="flex items-center gap-2 text-xs text-[var(--aegis-text-muted)]">
        <ShieldAlert className="h-4 w-4" />
        <span>Cryptographic Shamir share reconstruction and signature verification are enforced by Member 1 backend services.</span>
      </div>

      <ReauthModal
        open={pendingDecision !== null}
        actionLabel={`Trustee ${pendingDecision ?? ''}`}
        onClose={() => setPendingDecision(null)}
        onConfirmed={() => {
          if (pendingDecision) executeDecision(pendingDecision)
        }}
      />
    </div>
  )
}
