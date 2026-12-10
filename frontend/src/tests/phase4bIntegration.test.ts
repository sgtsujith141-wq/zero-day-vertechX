import { beforeEach, describe, expect, it } from 'vitest'
import { ApiHttpError, classifyHttpStatus, getLocalOperatorBridge, httpExamLifecycle, httpServices } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'
import { DEMO_USERS } from '@/mocks/fixtures/seedData'

describe('Phase 4B & Live Backend Integration Readiness', () => {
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

  it('preserves isolated external answer queue and suspended session state across sign-out', () => {
    const centreAdmin = DEMO_USERS.find((u) => u.role === 'centre_admin')!
    useAegisStore.getState().setSession({
      sessionId: 'sess-centre-test',
      user: centreAdmin,
      issuedAt: new Date().toISOString(),
      expiresAt: new Date(Date.now() + 3600_000).toISOString(),
      verifiedFactors: ['password', 'otp'],
      isSimulated: true,
    })

    const target = useAegisStore.getState().studentSessions[0]!
    useAegisStore.getState().answerQueue.enqueue({
      sessionId: target.sessionId,
      questionId: 'Q001',
      optionIndex: 2,
    })
    useAegisStore.setState((s) => ({
      studentSessions: s.studentSessions.map((sess) =>
        sess.sessionId === target.sessionId
          ? { ...sess, securityState: 'suspended', answers: { ...sess.answers, Q001: 2 }, suspensionReason: 'Policy suspension' }
          : sess
      ),
    }))

    // Sign out
    useAegisStore.getState().setSession(null)

    const afterSignOut = useAegisStore.getState().studentSessions.find((s) => s.sessionId === target.sessionId)!
    expect(afterSignOut.securityState).toBe('suspended')
    expect(afterSignOut.answers['Q001']).toBe(2)
    expect(afterSignOut.suspensionReason).toBe('Policy suspension')
    expect(useAegisStore.getState().answerQueue.getPendingCount(target.sessionId)).toBe(1)
  })

  it('classifies HTTP error statuses explicitly including 401/403/404/409/422/501/503 and exposes GhostForge + D047 routes', () => {
    expect(classifyHttpStatus(401)).toBe('unauthorized')
    expect(classifyHttpStatus(403)).toBe('forbidden')
    expect(classifyHttpStatus(404)).toBe('not_found')
    expect(classifyHttpStatus(409)).toBe('conflict')
    expect(classifyHttpStatus(422)).toBe('validation_error')
    expect(classifyHttpStatus(501)).toBe('not_implemented')
    expect(classifyHttpStatus(503)).toBe('service_unavailable')

    const timeoutErr = new ApiHttpError({
      status: 408,
      code: 'timeout',
      detail: 'Aborted',
      path: '/api/v1/exams/EX/papers:generate',
      isTimeout: true,
    })
    expect(timeoutErr.isTimeout).toBe(true)

    expect(typeof httpExamLifecycle.generatePapers).toBe('function')
    expect(typeof httpExamLifecycle.getPaperAnalytics).toBe('function')
    expect(typeof httpExamLifecycle.createIncident).toBe('function')
    expect(typeof httpExamLifecycle.correlateIncident).toBe('function')
    expect(typeof httpExamLifecycle.submitIncidentReview).toBe('function')
  })

  it('rejects unimplemented live auth and setter adapters with HTTP 501 without mock fallback', async () => {
    await expect(httpServices.auth.resolveAccount('m.kulkarni')).rejects.toMatchObject({
      status: 501,
      code: 'not_implemented',
    })
    await expect(
      httpServices.generation.createQuestion(null as never, {
        topicId: 'T01',
        stem: 'Synthetic stem text over fifteen characters.',
        options: ['A', 'B', 'C', 'D'],
        correctOptionIndex: 0,
        difficultyB: 0,
      })
    ).rejects.toMatchObject({
      status: 501,
      code: 'not_implemented',
    })
  })
})
