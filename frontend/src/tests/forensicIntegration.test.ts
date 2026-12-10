import { beforeEach, describe, expect, it } from 'vitest'
import { localOperatorFetch } from '@/services/http/httpServices'
import { mockServices } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'

describe('M1 Forensic Integration (8a6fe41)', () => {
  beforeEach(() => {
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
    useAegisStore.getState().setOperatorToken(null)
  })

  it('distinguishes release_evidence tokensIssued from decryptionConfirmed', async () => {
    const authUser = await mockServices.auth.resolveAccount('m.kulkarni')
    const authSession = await mockServices.auth.completeLogin(authUser.id, ['password', 'otp'])

    const t3 = await mockServices.auth.resolveAccount('trustee.three')
    const t3Session = await mockServices.auth.completeLogin(t3.id, ['password', 'fingerprint_sim'])
    await mockServices.trustee.castDecision(t3Session, 'approve', 'Verified')

    const before = useAegisStore.getState().releaseState.releaseEvidence
    expect(before.tokensIssued).toBe(14)
    expect(before.decryptionConfirmed).toBe(0)

    const res = await mockServices.release.attemptOnlineRelease(authSession, 'C001')
    expect(res.ok).toBe(true)
    expect(res.releaseState.releaseEvidence.tokensIssued).toBe(15)
    expect(res.releaseState.releaseEvidence.decryptionConfirmed).toBe(0)
    expect(res.releaseState.releaseEvidence.decryptionUnconfirmed).toBe(15)
  })

  it('rejects /local/v1/* calls without an authorized in-memory X-Operator-Token', async () => {
    await expect(localOperatorFetch('/local/v1/connectivity')).rejects.toThrow(
      /X-Operator-Token required/i
    )
  })

  it('supports Evidence Vault integrity verification and custody tracking', () => {
    const store = useAegisStore.getState()
    store.addEvidenceRecord({
      evidenceId: 'EVD-0002',
      examId: 'EX-DEMO2026',
      originalName: 'scan.pdf',
      mediaType: 'application/pdf',
      sha256: 'a'.repeat(64),
      uploadedAt: '2026-12-10T12:00:00Z',
      extractionStatus: 'ocr_required',
      flags: ['no_usable_text_layer'],
      isDerived: false,
      integrityVerified: false,
      custodyEntries: [{ timestamp: '2026-12-10T12:00:00Z', actor: 'usr-forensic-01', action: 'uploaded' }],
    })
    store.verifyEvidenceRecord('EVD-0002', 'usr-forensic-01')
    const updated = useAegisStore.getState().evidenceRecords.find((e) => e.evidenceId === 'EVD-0002')
    expect(updated?.integrityVerified).toBe(true)
    expect(updated?.custodyEntries).toHaveLength(2)
  })
})
