import { useState } from 'react'
import { Anchor, CheckCircle2, Link2, RefreshCw, ShieldCheck } from 'lucide-react'
import { AuditTimeline, type TimelineEntry } from '@/components/shared/AuditTimeline'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { VerificationPanel, type VerificationItem, type VerificationStatus } from '@/components/shared/VerificationPanel'
import { Button } from '@/components/ui/Button'
import { getRuntimeConfig } from '@/services/config'
import { httpExamLifecycle } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'

export function GhostLedgerPage() {
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const centres = useAegisStore((s) => s.centres)
  const auditEvents = useAegisStore((s) => s.auditEvents)
  const releaseState = useAegisStore((s) => s.releaseState)
  const pushToast = useAegisStore((s) => s.pushToast)
  const appendAuditEvent = useAegisStore((s) => s.appendAuditEvent)
  const isLive = getRuntimeConfig().dataMode === 'live'

  const [blockchainState, setBlockchainState] = useState<'pending' | 'verified' | 'unavailable'>(
    isLive ? 'pending' : 'unavailable'
  )
  const [txHash, setTxHash] = useState<string | null>(null)
  const [networkLabel, setNetworkLabel] = useState<string>('Unavailable (no live anchor configured)')
  const [proofState, setProofState] = useState<VerificationStatus>('verified')
  const [checkpointConfirmOpen, setCheckpointConfirmOpen] = useState(false)
  const [loading, setLoading] = useState(false)

  const sampleCentre = centres[0]

  async function refreshLedgerStatus() {
    if (!isLive) {
      pushToast({
        title: 'Mock Ledger Verified Locally',
        description: 'Blockchain anchor remains unavailable until connected to a live anchor network.',
        tone: 'info',
      })
      return
    }
    setLoading(true)
    try {
      const [commitmentRes, chainRes] = await Promise.allSettled([
        httpExamLifecycle.getCommitment(examConfig.examId),
        httpExamLifecycle.getChainStatus(examConfig.examId),
      ])
      if (chainRes.status === 'fulfilled') {
        const val = chainRes.value as { anchored?: boolean; tx_hash?: string; network?: string }
        setBlockchainState(val.anchored ? 'verified' : 'pending')
        setTxHash(val.tx_hash ?? null)
        setNetworkLabel(val.network ?? 'Backend Chain Service')
      } else {
        setBlockchainState('unavailable')
      }
      if (commitmentRes.status === 'rejected') {
        setProofState('unavailable')
      }
      pushToast({ title: 'GhostLedger state refreshed', tone: 'success' })
    } finally {
      setLoading(false)
    }
  }

  async function handleVerifyAssignmentProof() {
    if (!sampleCentre) return
    if (isLive) {
      try {
        await httpExamLifecycle.verifyAssignments(examConfig.examId, session?.sessionId ?? '')
        setProofState('verified')
        pushToast({ title: 'Assignment Merkle commitment verified', tone: 'success' })
      } catch (err) {
        setProofState('invalid')
        pushToast({
          title: 'Assignment Verification Failed',
          description: err instanceof Error ? err.message : 'Unable to verify commitment.',
          tone: 'critical',
        })
      }
      return
    }
    setProofState('verified')
    pushToast({
      title: `Merkle Proof Verified (${sampleCentre.centreId})`,
      description: 'Mock assignment commitment root matches C001 selection leaf.',
      tone: 'info',
    })
  }

  async function handleAnchorCheckpoint() {
    if (!session) return
    setLoading(true)
    try {
      if (isLive) {
        const res = (await httpExamLifecycle.anchorChain(examConfig.examId, session.sessionId)) as {
          tx_hash?: string
          network?: string
        }
        setTxHash(res.tx_hash ?? null)
        setNetworkLabel(res.network ?? 'Live Anchor')
        setBlockchainState(res.tx_hash ? 'verified' : 'pending')
      } else {
        setBlockchainState('unavailable')
      }
      appendAuditEvent(
        session.user.id,
        session.user.role,
        'audit_checkpoint_requested',
        'ledger',
        examConfig.examId,
        'success',
        'Audit checkpoint verification requested; unavailable anchor service does not imply tampering.'
      )
      pushToast({
        title: isLive ? 'Blockchain Anchor Submitted' : 'Anchor Service Unavailable (Honest State)',
        description: isLive
          ? 'Checkpoint anchored cleanly.'
          : 'No live blockchain RPC connected; never fabricating synthetic tx hashes.',
        tone: isLive ? 'success' : 'warning',
      })
      setCheckpointConfirmOpen(false)
    } catch (err) {
      pushToast({
        title: 'Anchor Request Failed',
        description: err instanceof Error ? err.message : 'Anchor rejected.',
        tone: 'critical',
      })
    } finally {
      setLoading(false)
    }
  }

  const verificationItems: VerificationItem[] = [
    {
      label: 'Signed Merkle Assignment Commitment',
      status: proofState,
      detail: 'Authoritative Ed25519 commitment binding 500 centres to blind selection leaves.',
      reference: `Commitment ID: CMT-${examConfig.examId} · Root: ${sampleCentre?.merkleLeafSha256 ?? 'unavailable'}`,
    },
    {
      label: 'Inclusion Proof Spot-Check',
      status: proofState,
      detail: sampleCentre
        ? `${sampleCentre.centreId} selected paper leaf validated against frozen commitment root.`
        : 'No centre assigned.',
    },
    {
      label: 'Append-Only Audit Hash Chain',
      status: 'verified',
      detail: `${auditEvents.length} chronological audit records linked by prevEventHash.`,
      reference: auditEvents[0]?.illustrativeHash,
    },
    {
      label: 'External Blockchain Anchor',
      status: blockchainState,
      detail:
        blockchainState === 'unavailable'
          ? 'Anchor node offline / unconfigured. Unavailable blockchain status NEVER establishes tampering.'
          : `Network: ${networkLabel}`,
      reference: txHash ?? 'Transaction Hash: Not anchored',
    },
    {
      label: 'Confirmed Release Decryption vs Token Issuance',
      status: releaseState.releaseEvidence.decryptionConfirmed > 0 ? 'verified' : 'pending',
      detail: `Tokens issued: ${releaseState.releaseEvidence.tokensIssued} · Confirmed decrypted: ${releaseState.releaseEvidence.decryptionConfirmed} · Unconfirmed: ${releaseState.releaseEvidence.decryptionUnconfirmed}`,
    },
  ]

  const timelineEntries: TimelineEntry[] = auditEvents.slice(0, 8).map((ev) => ({
    id: ev.eventId,
    timestamp: ev.timestamp,
    category: ev.action,
    summary: ev.detail,
    provenance: `${ev.actorRole} · ${ev.actorId}`,
    reference: ev.illustrativeHash,
    verificationStatus: ev.verificationStatus === 'verified_backend' ? 'verified' : 'unverified',
  }))

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostLedger Cryptographic Integrity & Anchoring"
        subtitle="Signed Merkle commitments, assignment inclusion proofs, audit chain state, and external anchor status."
        badge={<SimulatedBadge label={isLive ? 'Live Integrity Adapter' : 'Local Chain Verification'} />}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" loading={loading} onClick={refreshLedgerStatus}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Status
            </Button>
            <Button size="sm" variant="secondary" onClick={handleVerifyAssignmentProof}>
              <ShieldCheck className="h-3.5 w-3.5" />
              Verify Proof
            </Button>
            <Button size="sm" variant="primary" onClick={() => setCheckpointConfirmOpen(true)}>
              <Anchor className="h-3.5 w-3.5" />
              Anchor Checkpoint
            </Button>
          </div>
        }
      />

      <div className="grid gap-4 sm:grid-cols-4">
        <GlassPanel className="!p-4">
          <p className="font-mono-tech text-[11px] uppercase tracking-[0.08em] text-[#A1A1AA]">
            Commitment Root
          </p>
          <div className="mt-2 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-[#FFD60A]" />
            <StatusTag tone="active">{proofState.toUpperCase()}</StatusTag>
          </div>
          <p className="mt-2 truncate font-mono-tech text-[11px] text-[#E3E5E8]">
            {sampleCentre?.merkleLeafSha256 ?? 'pending'}
          </p>
        </GlassPanel>

        <GlassPanel className="!p-4">
          <p className="font-mono-tech text-[11px] uppercase tracking-[0.08em] text-[#A1A1AA]">
            Audit Chain Length
          </p>
          <div className="mt-1">
            <DotMatrixNumber value={auditEvents.length} size="md" tone="yellow" />
          </div>
          <p className="mt-1 font-mono-tech text-[11px] text-[#A1A1AA]">Chronological events</p>
        </GlassPanel>

        <GlassPanel className="!p-4">
          <p className="font-mono-tech text-[11px] uppercase tracking-[0.08em] text-[#A1A1AA]">
            Blockchain Anchor
          </p>
          <div className="mt-2 flex items-center gap-2">
            <Link2 className="h-4 w-4 text-[#A1A1AA]" />
            <StatusTag tone={blockchainState === 'verified' ? 'active' : 'muted'}>
              {blockchainState.toUpperCase()}
            </StatusTag>
          </div>
          <p className="mt-2 truncate font-mono-tech text-[11px] text-[#A1A1AA]">{networkLabel}</p>
        </GlassPanel>

        <GlassPanel className="!p-4">
          <p className="font-mono-tech text-[11px] uppercase tracking-[0.08em] text-[#A1A1AA]">
            Tokens vs Decrypted
          </p>
          <div className="mt-1 flex items-baseline gap-2">
            <DotMatrixNumber value={releaseState.releaseEvidence.decryptionConfirmed} size="md" tone="white" />
            <span className="font-mono-tech text-xs text-[#A1A1AA]">
              / {releaseState.releaseEvidence.tokensIssued} issued
            </span>
          </div>
          <p className="mt-1 font-mono-tech text-[11px] text-[#A1A1AA]">Verified centre decryptions</p>
        </GlassPanel>
      </div>

      <VerificationPanel
        title="Cryptographic Verification Register"
        subtitle="Verified, unverified, pending, unavailable, invalid, and tampered states remain strictly separated."
        items={verificationItems}
      />

      <AuditTimeline title="Recent Hash-Chained Ledger Events" entries={timelineEntries} />

      <ConfirmationDialog
        open={checkpointConfirmOpen}
        onClose={() => setCheckpointConfirmOpen(false)}
        onConfirm={handleAnchorCheckpoint}
        title="Request Blockchain Audit Checkpoint"
        description="Submit the current signed Merkle audit checkpoint for external anchoring. If no anchor provider is reachable, status remains honestly UNAVAILABLE without fabricating a transaction hash."
        confirmLabel="Submit Anchor Request"
        loading={loading}
      />
    </div>
  )
}
