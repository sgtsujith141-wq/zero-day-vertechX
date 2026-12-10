import { beforeEach, describe, expect, it } from 'vitest'
import { getLocalOperatorBridge } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'
import { DEMO_USERS } from '@/mocks/fixtures/seedData'

describe('Phase 4B integration readiness', () => {
  beforeEach(() => {
    useAegisStore.getState().resetDemoState()
  })

  it('tracks all 7 release_evidence stages in ReleaseState', () => {
    const { releaseEvidence } = useAegisStore.getState().releaseState
    expect(releaseEvidence.assigned).toBe(500)
    expect(releaseEvidence.distributed).toBe(486)
    expect(releaseEvidence.tokensIssued).toBe(14)
    expect(releaseEvidence.decryptionConfirmed).toBe(0)
    expect(releaseEvidence.decryptionUnconfirmed).toBe(14)
    expect(releaseEvidence.decryptionRejected).toBe(0)
    expect(releaseEvidence.candidateSessionStarted).toBe(0)
  })

  it('includes ok and rejected PDF intake states with parser flags in evidenceRecords', () => {
    const records = useAegisStore.getState().evidenceRecords
    const ok = records.find((r) => r.extractionStatus === 'ok')
    const rejected = records.find((r) => r.extractionStatus === 'rejected')
    expect(ok?.flags).toContain('text_layer_present')
    expect(rejected?.flags).toContain('encrypted_pdf')
    expect(rejected?.isDerived).toBe(false)
  })

  it('enforces X-Operator-Token in LocalOperatorBridge without storing secrets in env', async () => {
    const bridge = getLocalOperatorBridge('mock')
    expect(bridge.hasSessionToken()).toBe(false)
    await expect(bridge.request('/local/v1/status')).rejects.toThrow('X-Operator-Token')

    useAegisStore.getState().setOperatorToken('DEMO-OP-TOKEN-0001')
    expect(bridge.hasSessionToken()).toBe(true)
    const res = await bridge.request<{ ok: boolean; simulated: boolean }>('/local/v1/status')
    expect(res.ok).toBe(true)
    expect(res.simulated).toBe(true)

    // Signing out clears in-memory operatorToken
    useAegisStore.getState().setSession(null)
    expect(useAegisStore.getState().operatorToken).toBeNull()
  })

  it('preserves suspended exam session answers and incident state across sign-out', () => {
    const student = DEMO_USERS.find((u) => u.role === 'student')!
    useAegisStore.getState().setSession({
      sessionId: 'sess-student-test',
      user: student,
      issuedAt: new Date().toISOString(),
      expiresAt: new Date(Date.now() + 3600_000).toISOString(),
      verifiedFactors: ['password', 'otp'],
      isSimulated: true,
    })

    const target = useAegisStore.getState().studentSessions.find((s) => s.studentUserId === student.id)!
    useAegisStore.setState((s) => ({
      studentSessions: s.studentSessions.map((sess) =>
        sess.sessionId === target.sessionId
          ? { ...sess, securityState: 'suspended', answers: { ...sess.answers, Q001: 2 }, suspensionReason: 'Simulated tab switch' }
          : sess
      ),
    }))

    // Sign out
    useAegisStore.getState().setSession(null)

    const afterSignOut = useAegisStore.getState().studentSessions.find((s) => s.sessionId === target.sessionId)!
    expect(afterSignOut.securityState).toBe('suspended')
    expect(afterSignOut.answers['Q001']).toBe(2)
    expect(afterSignOut.suspensionReason).toBe('Simulated tab switch')
  })
})
