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
import { httpExamLifecycle } from '@/services/http/httpServices'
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

  it('requires temporal confirmation and enforces cooldown in GhostEyeDetector', () => {
    const eye = new GhostEyeDetector({
      requiredConsecutiveFrames: 3,
      cooldownMs: 10_000,
      confidenceThreshold: 0.6,
    })

    const base = {
      kind: 'bright_rectangular_object_in_fov' as const,
      detected: true,
      confidence: 0.85,
      centreId: 'C001',
      hallId: 'H01',
      terminalId: 'TERM-01',
    }

    expect(eye.evaluateObservation(base, 1000)).toBeNull()
    expect(eye.evaluateObservation(base, 2000)).toBeNull()
    const obs = eye.evaluateObservation(base, 3000)
    expect(obs?.classification).toBe('observation_requires_review')
    expect(obs?.noCovertDeviceScanning).toBe(true)
    expect(obs?.noImeiOrGpsAccess).toBe(true)

    // Cooldown suppresses immediate repeat
    expect(eye.evaluateObservation(base, 4000)).toBeNull()
    // After cooldown expires, emits next corroborated observation
    expect(eye.evaluateObservation(base, 15_000)).not.toBeNull()
  })

  it('detects camera interruption vs local skin-region presence and keeps identity matching simulated', () => {
    const detector = new LocalFacePresenceDetector({ requiredConsecutiveFrames: 2 })
    const interrupted = detector.analyzePixels(new Uint8ClampedArray(0), 0, 0, false)
    expect(interrupted.lastAnalysis?.quality).toBe('no_signal')
    expect(interrupted.confirmedPresent).toBe(false)

    // Build synthetic 20x20 RGBA frame with skin-like YCbCr center pixel values (R=210,G=150,B=125)
    const width = 20
    const height = 20
    const buf = new Uint8ClampedArray(width * height * 4)
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const idx = (y * width + x) * 4
        const inCenter = x >= 6 && x <= 14 && y >= 4 && y <= 16
        buf[idx] = inCenter ? 210 : 30
        buf[idx + 1] = inCenter ? 150 : 30
        buf[idx + 2] = inCenter ? 125 : 30
        buf[idx + 3] = 255
      }
    }

    const f1 = detector.analyzePixels(buf, width, height, true)
    expect(f1.lastAnalysis?.facePresenceDetected).toBe(true)
    expect(f1.confirmedPresent).toBe(false)
    const f2 = detector.analyzePixels(buf, width, height, true)
    expect(f2.confirmedPresent).toBe(true)
    expect(f2.identityMatchingSimulated).toBe(true)
    expect(f2.livenessSimulated).toBe(true)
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
