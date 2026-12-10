import { describe, expect, it, vi } from 'vitest'
import { AnswerOperationQueue } from '@/features/student/answerQueue'
import {
  createOpticsExperimentRecord,
  summarizeOpticsComparisons,
} from '@/features/ghostoptics/opticsExperiment'
import { evaluateTiledWatermarkSurvival } from '@/features/ghostmark/watermarkRobustness'
import { DEMO_USERS } from '@/mocks/fixtures/seedData'
import { RuntimeDeviceSecurityProvider } from '@/security/capabilities/deviceSecurityProvider'
import {
  DISCONTINUED_ROUTES,
  hasSecurityCapability,
  ORDINARY_PORTAL_ROLES,
  ROLE_REGISTRY,
} from '@/security/permissions/registry'
import { SecurityEventPipeline } from '@/security/pipeline/securityEventPipeline'
import { mockServices } from '@/services/mock/mockServices'
import { httpExamLifecycle, httpServices } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'
import {
  getPlatformCaptureProfile,
  isAllowedIpcChannel,
  isTrustedRendererOrigin,
} from '../../electron/ipcSchema'

describe('Cybersecurity scope cleanup, six-role architecture & backend boundaries', () => {
  it('enforces 6 ordinary portal roles, maintenance isolation, and zero legacy Student/Invigilator routes', async () => {
    expect(ORDINARY_PORTAL_ROLES).toEqual([
      'exam_authority',
      'trustee',
      'centre_admin',
      'paper_setter',
      'security_ops',
      'candidate',
    ])
    expect(Object.keys(ROLE_REGISTRY)).toContain('super_admin')
    expect(DISCONTINUED_ROUTES).toContain('/student')
    expect(DISCONTINUED_ROUTES).toContain('/invigilator')
    expect(hasSecurityCapability('security_ops', ['forensics'], 'forensics')).toBe(true)
    expect(hasSecurityCapability('security_ops', ['forensics'], 'audit')).toBe(false)

    const getUserMediaSpy = vi.fn()
    Object.defineProperty(globalThis.navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: getUserMediaSpy },
    })

    for (const user of DEMO_USERS) {
      expect(user.authPolicy.requiredFactors).not.toContain('face_sim')
      expect(user.authPolicy.requiredFactors).not.toContain('fingerprint_sim')
      const session = await mockServices.auth.completeLogin(user.id, user.authPolicy.requiredFactors)
      expect(session.user.role).toBe(user.role)
    }

    expect(getUserMediaSpy).not.toHaveBeenCalled()
  })

  it('supports manual Centre Admin incident reporting and Security Operations triage without camera modules', async () => {
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)

    const centreAdmin = DEMO_USERS.find((u) => u.role === 'centre_admin')!
    const centreSession = await mockServices.auth.completeLogin(
      centreAdmin.id,
      centreAdmin.authPolicy.requiredFactors
    )

    const reported = await mockServices.incidents.reportIncident(centreSession, {
      centreId: 'C001',
      hallId: 'HALL-A',
      terminalId: 'TERM-C001-01',
      sessionId: 'SES-C001-001',
      eventType: 'suspected_external_phone',
      detectionMethod: 'invigilator_report',
      availableEvidence: 'Manual incident logged by centre administrator.',
    })
    expect(reported.detectionMethod).toBe('invigilator_report')
    expect(reported.status).toBe('open')

    const secops = DEMO_USERS.find((u) => u.role === 'security_ops')!
    const secSession = await mockServices.auth.completeLogin(
      secops.id,
      secops.authPolicy.requiredFactors
    )
    const updated = await mockServices.incidents.updateIncidentStatus(
      secSession,
      reported.incidentId,
      'investigating',
      'Triaged in Security Operations'
    )
    expect(updated.status).toBe('investigating')
  })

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

    const flushRes = await pipeline.flushFailed()
    expect(flushRes.acked).toBe(1)
    expect(pipeline.getQueueSnapshot()[0]?.status).toBe('acked')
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

    let count = 0
    const firstTry = await queue.flush(async () => {
      count += 1
      if (count === 2) throw new Error('Simulated drop')
    })
    expect(firstTry.synced).toBe(1)
    expect(firstTry.failed).toBe(1)
    expect(queue.getPendingCount('S-1')).toBe(1)

    const secondTry = await queue.flush(async () => {})
    expect(secondTry.synced).toBe(1)
    expect(queue.getPendingCount('S-1')).toBe(0)
  })

  it('requires retrieval purpose, handles HTTP 501, and parses GhostTraceAdapter metadata', async () => {
    await expect(
      httpExamLifecycle.retrieveEvidenceContent('EX-DEMO2026', 'EVD-0001', '   ', 'tok')
    ).rejects.toThrow('purpose')

    const fetchMock = vi.fn().mockResolvedValue(new Response('', { status: 501, statusText: 'Not Implemented' }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(httpExamLifecycle.getDashboard('EX-DEMO2026')).rejects.toThrow('HTTP 501')

    const forensicUser = DEMO_USERS.find((u) => u.role === 'security_ops')!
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
        verifiedFactors: ['password', 'otp'],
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
