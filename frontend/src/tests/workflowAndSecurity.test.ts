import { beforeEach, describe, expect, it } from 'vitest'
import { SEED_QUESTIONS } from '@/mocks/fixtures/seedData'
import { browserCaptureProvider } from '@/security/capabilities/captureProtection'
import { mockServices } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'

describe('Release Quorum, Student Exam, GhostKill, GhostTrace & Security Capabilities', () => {
  beforeEach(() => {
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
  })

  it('blocks release when trustee quorum < 3 or scheduled time is in the future, and succeeds when both are met', async () => {
    const authUser = await mockServices.auth.resolveAccount('m.kulkarni')
    const authSession = await mockServices.auth.completeLogin(authUser.id, ['password', 'otp'])

    // Initially 2/5 trustees approved -> must reject
    const prematureQuorum = await mockServices.release.attemptOnlineRelease(authSession, 'C001')
    expect(prematureQuorum.ok).toBe(false)
    expect(prematureQuorum.message).toMatch(/insufficient trustee quorum/i)

    // Cast 3rd trustee approval
    const t3 = await mockServices.auth.resolveAccount('trustee.three')
    const t3Session = await mockServices.auth.completeLogin(t3.id, ['password', 'fingerprint_sim'])
    await mockServices.trustee.castDecision(t3Session, 'approve', 'Verified')

    // Set future scheduled release -> must reject
    await mockServices.release.setScheduledReleaseTime(
      authSession,
      new Date(Date.now() + 3600_000).toISOString()
    )
    const tooEarly = await mockServices.release.attemptOnlineRelease(authSession, 'C001')
    expect(tooEarly.ok).toBe(false)
    expect(tooEarly.message).toMatch(/scheduled release window/i)

    // Set open window -> must succeed
    await mockServices.release.setScheduledReleaseTime(
      authSession,
      new Date(Date.now() - 60_000).toISOString()
    )
    const okRes = await mockServices.release.attemptOnlineRelease(authSession, 'C001')
    expect(okRes.ok).toBe(true)
  })

  it('preserves student answers across GhostKill suspension and authorized recovery, without exposing answer keys', async () => {
    const student = await mockServices.auth.resolveAccount('CAND-2026-0042')
    const studentSession = await mockServices.auth.completeLogin(student.id, [
      'password',
      'aadhaar_sim',
      'face_sim',
    ])

    const examSess = await mockServices.exam.getStudentSession(studentSession)
    await mockServices.exam.startExam(studentSession, examSess.sessionId)

    const qs = await mockServices.exam.getExamQuestions(studentSession, examSess.sessionId)
    expect(qs.length).toBe(18)
    expect('correctOptionIndex' in qs[0]).toBe(false)
    expect('setterId' in qs[0]).toBe(false)

    await mockServices.exam.saveAnswer(studentSession, examSess.sessionId, qs[0].id, 2)

    // Invigilator suspends session
    const invig = await mockServices.auth.resolveAccount('invig.halla')
    const invigSession = await mockServices.auth.completeLogin(invig.id, ['password', 'otp'])
    const suspended = await mockServices.exam.suspendSession(
      invigSession,
      examSess.sessionId,
      'Simulated focus loss'
    )
    expect(suspended.securityState).toBe('suspended')
    expect(suspended.answers[qs[0].id]).toBe(2)

    // Student cannot read questions while suspended
    await expect(mockServices.exam.getExamQuestions(studentSession, examSess.sessionId)).rejects.toThrow(
      /concealed/i
    )

    // Invigilator authorizes recovery -> student resumes with preserved answer
    await mockServices.exam.authorizeRecovery(invigSession, examSess.sessionId, 'Desk cleared')
    const resumed = await mockServices.exam.resumeAfterRecovery(studentSession, examSess.sessionId)
    expect(resumed.securityState).toBe('resumed')
    expect(resumed.answers[qs[0].id]).toBe(2)
  })

  it('validates GhostTrace 20-90 leaked item constraint and generates probabilistic report', async () => {
    const forensic = await mockServices.auth.resolveAccount('f.bhattacharya')
    const session = await mockServices.auth.completeLogin(forensic.id, ['password', 'otp'])

    await expect(
      mockServices.forensic.submitLeakInvestigation(session, {
        title: 'Too small',
        sourceDocumentName: 'small.txt',
        rawText: 'Line 1\nLine 2',
        isSimulatedExtraction: false,
      })
    ).rejects.toThrow(/20 to 90/)

    const validText = SEED_QUESTIONS.slice(0, 20)
      .map((q) => q.stem)
      .join('\n')
    const report = await mockServices.forensic.submitLeakInvestigation(session, {
      title: 'Valid 20-item leak',
      sourceDocumentName: 'sample-20.txt',
      rawText: validText,
      isSimulatedExtraction: true,
    })
    expect(report.extractedCount).toBe(20)
    expect(report.paperHypotheses.length).toBeGreaterThan(0)
  })

  it('reports native OS capture enforcement as unavailable in browser mode and generates valid demo watermark tokens', () => {
    const caps = browserCaptureProvider.discoverCapabilities()
    expect(caps.nativeEnforcementAvailable).toBe(false)
    expect(caps.deploymentMode).toBe('browser_dev')

    const wm = mockServices.watermark.generatePayload({
      examId: 'EX-DEMO2026',
      centreId: 'C001',
      paperId: 'P0002',
      sessionId: 'SES-C001-001',
      pageOrQuestionRef: 'Q0001',
    })
    const check = mockServices.watermark.verifyPayloadToken(wm.token)
    expect(check.validFormat).toBe(true)
    expect(check.signatureStatus).toBe('unsigned_demo')
  })
})
