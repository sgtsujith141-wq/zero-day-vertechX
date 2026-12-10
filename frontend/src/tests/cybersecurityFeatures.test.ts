import { describe, expect, it, vi } from 'vitest'
import { AnswerOperationQueue } from '@/features/student/answerQueue'
import {
  createOpticsExperimentRecord,
  summarizeOpticsComparisons,
} from '@/features/ghostoptics/opticsExperiment'
import { evaluateTiledWatermarkSurvival } from '@/features/ghostmark/watermarkRobustness'
import { WebAuthnHarness } from '@/security/auth/webAuthnHarness'
import { LocalFacePresenceDetector } from '@/security/biometrics/facePresenceDetector'
import { RuntimeDeviceSecurityProvider } from '@/security/capabilities/deviceSecurityProvider'
import { SecurityEventPipeline } from '@/security/pipeline/securityEventPipeline'
import { GhostEyeDetector } from '@/security/vision/ghostEyeDetector'
import { httpExamLifecycle, httpServices } from '@/services/http/httpServices'
import { DEMO_USERS } from '@/mocks/fixtures/seedData'
import {
  getPlatformCaptureProfile,
  isAllowedIpcChannel,
  isTrustedRendererOrigin,
} from '../../electron/ipcSchema'

describe('Cybersecurity implementation & hardware/backend boundaries', () => {
  it('validates, deduplicates, rate-limits, and retries security events', async () => {
    let failNext = true
    const audited: string[] = []
    const pipeline = new SecurityEventPipeline({
      dedupWindowMs: 5000,
      maxEventsPerMinute: 2,
      onAudit: (ev) => audited.push(ev.eventId),
      onTransmit: async () => {
        if (failNext) {
          failNext = false
          throw new Error('Network offline')
        }
      },
    })

    const invalid = await pipeline.ingest({
      examId: '',
      centreId: 'C001',
      hallId: 'H01',
      terminalId: 'TERM-01',
      sessionId: 'S01',
      sourceModule: 'GhostShield',
      detectionMethod: 'focus_listener',
      category: 'window_blur',
      severity: 'medium',
      observedConfidence: null,
      verificationStatus: 'unverified_observation',
      evidenceRefs: [],
      reviewRequired: true,
      policyMode: 'standard',
      detail: 'Missing examId',
    })
    expect(invalid.accepted).toBe(false)

    const first = await pipeline.ingest(
      {
        examId: 'EX-DEMO2026',
        centreId: 'C001',
        hallId: 'H01',
        terminalId: 'TERM-01',
        sessionId: 'S01',
        sourceModule: 'GhostShield',
        detectionMethod: 'focus_listener',
        category: 'window_blur',
        severity: 'medium',
        observedConfidence: null,
        verificationStatus: 'unverified_observation',
        evidenceRefs: [],
        reviewRequired: true,
        policyMode: 'standard',
        detail: 'Focus lost',
      },
      10_000
    )
    expect(first.accepted).toBe(true)
    expect(audited).toHaveLength(1)
    expect(pipeline.getQueueSnapshot()[0]?.status).toBe('failed')

    // Deduplicated within 5s window
    const dup = await pipeline.ingest(
      {
        examId: 'EX-DEMO2026',
        centreId: 'C001',
        hallId: 'H01',
        terminalId: 'TERM-01',
        sessionId: 'S01',
        sourceModule: 'GhostShield',
        detectionMethod: 'focus_listener',
        category: 'window_blur',
        severity: 'medium',
        observedConfidence: null,
        verificationStatus: 'unverified_observation',
        evidenceRefs: [],
        reviewRequired: true,
        policyMode: 'standard',
        detail: 'Duplicate within window',
      },
      12_000
    )
    expect(dup.accepted).toBe(false)
    expect(dup.reason).toBe('deduplicated_within_window')

    // Flush retries and acknowledges
    const flushRes = await pipeline.flushFailed()
    expect(flushRes.acked).toBe(1)
    expect(pipeline.getQueueSnapshot()[0]?.status).toBe('acked')
  })

  it('requires temporal confirmation and enforces cooldown on COCO-SSD observations in GhostEyeDetector', async () => {
    const fakeCoco = {
      detect: vi.fn().mockResolvedValue([
        { bbox: [10, 10, 80, 120] as [number, number, number, number], class: 'person', score: 0.91 },
        { bbox: [40, 40, 20, 35] as [number, number, number, number], class: 'cell phone', score: 0.85 },
      ]),
    }
    const eye = new GhostEyeDetector(
      {
        requiredConsecutiveFrames: 3,
        cooldownMs: 10_000,
        confidenceThreshold: 0.6,
      },
      fakeCoco
    )
    expect(eye.getModelInfo().status).toBe('ready')

    const ctx = {
      cameraTrackLive: true,
      centreId: 'C001',
      hallId: 'H01',
      terminalId: 'TERM-01',
    }
    const stubCanvas = {} as HTMLCanvasElement

    const r1 = await eye.inspectFrame(stubCanvas, ctx, 1000)
    expect(r1.detections).toHaveLength(2)
    expect(r1.observations).toHaveLength(0)

    const r2 = await eye.inspectFrame(stubCanvas, ctx, 2000)
    expect(r2.observations).toHaveLength(0)

    const r3 = await eye.inspectFrame(stubCanvas, ctx, 3000)
    expect(r3.observations).toHaveLength(1)
    const obs = r3.observations[0]!
    expect(obs.kind).toBe('cell_phone_in_fov')
    expect(obs.classification).toBe('observation_requires_review')
    expect(obs.noCovertDeviceScanning).toBe(true)
    expect(obs.noImeiOrGpsAccess).toBe(true)

    // Cooldown suppresses immediate repeat
    const r4 = await eye.inspectFrame(stubCanvas, ctx, 4000)
    expect(r4.observations).toHaveLength(0)

    // After cooldown expires, emits next corroborated observation
    const r5 = await eye.inspectFrame(stubCanvas, ctx, 15_000)
    expect(r5.observations).toHaveLength(1)

    eye.dispose()
    expect(eye.getModelInfo().status).toBe('uninitialized')
  })

  it('detects camera interruption, bounding-box presence & multi-face cleanly without skin heuristics', async () => {
    const mockBlaze = {
      estimateFaces: vi
        .fn()
        .mockResolvedValueOnce([{ topLeft: [20, 20], bottomRight: [80, 90], probability: 0.94 }])
        .mockResolvedValueOnce([{ topLeft: [20, 20], bottomRight: [80, 90], probability: 0.96 }])
        .mockResolvedValueOnce([
          { topLeft: [10, 10], bottomRight: [50, 50], probability: 0.92 },
          { topLeft: [60, 10], bottomRight: [100, 50], probability: 0.89 },
        ]),
    }

    const detector = new LocalFacePresenceDetector({ requiredConsecutiveFrames: 2 }, mockBlaze)
    const interrupted = await detector.detectFrame(null, { cameraTrackLive: false })
    expect(interrupted.lastAnalysis?.quality).toBe('no_signal')
    expect(interrupted.confirmedPresent).toBe(false)

    // Bright grayscale pixel frame verifies image quality independent of skin chrominance
    const width = 10
    const height = 10
    const buf = new Uint8ClampedArray(width * height * 4).fill(120)
    const stubCanvas = {} as HTMLCanvasElement

    const f1 = await detector.detectFrame(stubCanvas, { cameraTrackLive: true, rgba: buf, width, height })
    expect(f1.lastAnalysis?.facePresenceDetected).toBe(true)
    expect(f1.lastAnalysis?.quality).toBe('optimal')
    expect(f1.confirmedPresent).toBe(false)

    const f2 = await detector.detectFrame(stubCanvas, { cameraTrackLive: true, rgba: buf, width, height })
    expect(f2.confirmedPresent).toBe(true)
    expect(f2.identityMatchingSimulated).toBe(true)
    expect(f2.livenessSimulated).toBe(true)

    const f3 = await detector.detectFrame(stubCanvas, { cameraTrackLive: true, rgba: buf, width, height })
    expect(f3.lastAnalysis?.multipleFacesDetected).toBe(true)

    detector.dispose()
    expect(detector.getModelInfo().status).toBe('uninitialized')
  })

  it('reports native enforcement unavailable in browser mode and gates exam start strictly', async () => {
    const provider = new RuntimeDeviceSecurityProvider()
    const report = await provider.inspect()
    expect(report.runtime).toBe('browser_dev')
    const capture = report.capabilities.find((c) => c.id === 'capture_exclusion')
    expect(capture?.state).toBe('unavailable')
    expect(capture?.verifiedEnforcement).toBe(false)

    const strictGate = provider.evaluateExamStartGate(report, false)
    expect(strictGate.allowed).toBe(false)
    expect(strictGate.missingMandatory).toContain('native_client')

    const devGate = provider.evaluateExamStartGate(report, true)
    expect(devGate.allowed).toBe(true)
    expect(devGate.devExceptionApplied).toBe(true)
  })

  it('validates Electron native IPC allowlist, trusted origins, and platform capture profiles', () => {
    expect(isAllowedIpcChannel('ghostshield:get-capabilities')).toBe(true)
    expect(isAllowedIpcChannel('shell:exec')).toBe(false)
    expect(isTrustedRendererOrigin('http://localhost:5173/exam', 'http://localhost:5173')).toBe(true)
    expect(isTrustedRendererOrigin('https://evil.example/phish', 'http://localhost:5173')).toBe(false)

    expect(getPlatformCaptureProfile('win32', true).platformAvailable).toBe(true)
    expect(getPlatformCaptureProfile('darwin', true).platformAvailable).toBe(true)
    expect(getPlatformCaptureProfile('linux', false).observedOutcome).toBe('unsupported_compositor')
  })

  it('enforces WebAuthn challenge expiry and honest capability limitations', async () => {
    const harness = new WebAuthnHarness()
    const caps = await harness.discoverCapabilities()
    expect(caps.cannotVerifySpecificBiometricType).toBe(true)
    expect(caps.noRawBiometricsExposed).toBe(true)
    expect(caps.requiresServerSignatureVerification).toBe(true)

    const ch = harness.issueChallenge('usr-trustee-1', 1000)
    const expired = await harness.authenticateWithChallenge(ch, ch.issuedAtMs + 5000)
    expect(expired.ok).toBe(false)
    expect(expired.status).toBe('challenge_expired')
  })

  it('prevents duplicate answer operations and preserves chronological queue across offline sync failures', async () => {
    const queue = new AnswerOperationQueue()
    const r1 = queue.enqueue({ opId: 'OP-1', sessionId: 'S-1', questionId: 'Q001', optionIndex: 1 })
    const dupId = queue.enqueue({ opId: 'OP-1', sessionId: 'S-1', questionId: 'Q001', optionIndex: 1 })
    const dupState = queue.enqueue({ sessionId: 'S-1', questionId: 'Q001', optionIndex: 1 })
    const r2 = queue.enqueue({ sessionId: 'S-1', questionId: 'Q002', optionIndex: 3, markForReview: true })

    expect(r1.enqueued).toBe(true)
    expect(dupId.enqueued).toBe(false)
    expect(dupState.enqueued).toBe(false)
    expect(r2.enqueued).toBe(true)
    expect(queue.getPendingCount('S-1')).toBe(2)

    // First sync fails on second operation
    let count = 0
    const firstTry = await queue.flush(async () => {
      count += 1
      if (count === 2) throw new Error('Simulated drop')
    })
    expect(firstTry.synced).toBe(1)
    expect(firstTry.failed).toBe(1)
    expect(queue.getPendingCount('S-1')).toBe(1)

    // Retry succeeds
    const secondTry = await queue.flush(async () => {})
    expect(secondTry.synced).toBe(1)
    expect(queue.getPendingCount('S-1')).toBe(0)
  })

  it('requires retrieval purpose and handles HTTP 501 without falling back to mock data', async () => {
    await expect(
      httpExamLifecycle.retrieveEvidenceContent('EX-DEMO2026', 'EVD-0001', '   ', 'tok')
    ).rejects.toThrow('purpose')

    const fetchMock = vi.fn().mockResolvedValue(new Response('', { status: 501, statusText: 'Not Implemented' }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(httpExamLifecycle.getDashboard('EX-DEMO2026')).rejects.toThrow('HTTP 501')

    // GhostTraceAdapter live response preserves adapterMode, evidenceBundleId & heuristic scoreKind
    const forensicUser = DEMO_USERS.find((u) => u.role === 'forensic_investigator')!
    const leakFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          adapter_mode: 'investigate_with_evidence(leak, inputs)',
          adapter_signature: 'sig-v1',
          submission_evidence_id: 'EVD-SUB-01',
          evidence_bundle_id: 'EVD-BUNDLE-99',
          report: {
            investigationId: 'INV-LIVE-01',
            leakId: 'LK-0001',
            title: 'Live Test',
            createdAt: '2026-12-10T12:00:00Z',
            sourceDocumentName: 'leak.txt',
            isSimulatedExtraction: false,
            extractedCount: 20,
            items: [],
            sourceClassification: 'centre_leak',
            paperHypotheses: [],
            setterHypotheses: [],
            overallConfidence: 0.72,
            estimatedDecoyFraction: 0.05,
            evidenceLimitations: ['Heuristic score only'],
            evidenceHash: 'a'.repeat(64),
            exposedCentreIds: ['C001'],
            status: 'completed',
            graph: { nodes: [], edges: [] },
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    )
    vi.stubGlobal('fetch', leakFetch)
    const ghostRes = await httpServices.forensic.submitLeakInvestigation(
      {
        sessionId: 'sess-f1',
        user: forensicUser,
        issuedAt: '2026-12-10T12:00:00Z',
        expiresAt: '2026-12-10T14:00:00Z',
        verifiedFactors: ['password'],
        isSimulated: true,
      },
      {
        title: 'Live Test',
        sourceDocumentName: 'leak.txt',
        rawText: Array.from({ length: 20 }, (_, i) => `Q${i + 1}`).join('\n'),
        isSimulatedExtraction: false,
      }
    )
    expect(ghostRes.adapterMode).toBe('investigate_with_evidence(leak, inputs)')
    expect(ghostRes.adapterSignature).toBe('sig-v1')
    expect(ghostRes.submissionEvidenceId).toBe('EVD-SUB-01')
    expect(ghostRes.evidenceBundleId).toBe('EVD-BUNDLE-99')
    expect(ghostRes.assignmentVerification).toBe('unavailable')
    expect(ghostRes.scoreKind).toBe('heuristic_score')

    vi.unstubAllGlobals()
  })

  it('logs GhostOptics empirical experiments and evaluates GhostMark tile survival honestly', () => {
    const rec = createOpticsExperimentRecord({
      mode: 'watermarked',
      displayResolution: '2560x1600',
      screenBrightnessPct: 75,
      cameraModel: 'Synthetic Camera Fixture A',
      captureDistanceCm: 45,
      captureAngleDeg: 15,
      lightingLuxNote: '350 lux indoor',
      humanReadabilityScore: 4,
      measuredOcrAccuracyPct: 82.5,
      watermarkRecovered: true,
      limitations: 'Browser CSS pattern cannot block external hardware camera capture.',
      isMeasuredResult: false,
    })
    const summary = summarizeOpticsComparisons([rec])
    expect(summary.totalRuns).toBe(1)
    expect(summary.watermarkRecoveryRate).toBe(100)
    expect(summary.meanOcrAccuracyPct).toBe(82.5)

    const survival = evaluateTiledWatermarkSurvival({
      tileCount: 12,
      retainedFraction: 0.5,
      perturbation: 'crop_50pct',
    })
    expect(survival.intactTiles).toBe(6)
    expect(survival.recoverable).toBe(true)
    expect(survival.disclaimer).toContain('do not establish individual guilt')
  })
})
