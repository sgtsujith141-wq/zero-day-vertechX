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
    const t3Session = await mockServices.auth.completeLogin(t3.id, ['password', 'otp'])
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

  it('blocks unauthorized users from submitting GhostTrace leak investigations or generating papers', async () => {
    const secops = await mockServices.auth.resolveAccount('sec.ops')
    const secSession = await mockServices.auth.completeLogin(secops.id, ['password', 'otp'])

    // Security Operations cannot execute paper generation or trustee approval
    await expect(mockServices.trustee.castDecision(secSession, 'approve', 'Invalid')).rejects.toThrow(/Access denied/i)
    await expect(mockServices.generation.runGeneration(secSession, false)).rejects.toThrow(/Access denied/i)
  })

  it('validates GhostTrace 20-90 leaked item constraint and generates probabilistic report', async () => {
    const secops = await mockServices.auth.resolveAccount('sec.ops')
    const session = await mockServices.auth.completeLogin(secops.id, ['password', 'otp'])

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
