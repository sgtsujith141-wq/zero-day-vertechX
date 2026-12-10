import { describe, expect, it } from 'vitest'
import officialFairnessJson from '../../../tests/fixtures/fairness_report.json'
import officialQuestionJson from '../../../tests/fixtures/question.json'
import {
  SEED_AUDIT_EVENTS,
  SEED_CENTRES,
  SEED_COMPLIANCE_CHECKS,
  SEED_FAIRNESS_REPORT,
  SEED_FORENSIC_REPORTS,
  SEED_QUESTIONS,
  SEED_TRUSTEE_APPROVALS,
  STUDENT_EXAM_QUESTIONS,
} from '@/mocks/fixtures/seedData'
import type {
  FairnessReport as BackendFairnessReport,
  Question as BackendQuestion,
} from '@/types/generated/backendSchemas'
import {
  fromBackendFairnessReport,
  fromBackendQuestion,
  fromBackendQuestionContent,
  SHARED_ID_PATTERNS,
  toBackendAuditEvent,
  toBackendCentre,
  toBackendComplianceResult,
  toBackendFairnessReport,
  toBackendLeakReport,
  toBackendLeakSubmission,
  toBackendQuestion,
  toBackendTrusteeApproval,
} from '@/types/mappers/contractMappers'

const officialQ = officialQuestionJson as unknown as BackendQuestion
const officialFairness = officialFairnessJson as unknown as BackendFairnessReport

describe('Shared Backend Contract v1.2.0 Alignment & Mappers', () => {
  it('enforces exact shared ID patterns and R02 offline centre count (100/500)', () => {
    expect(SEED_CENTRES).toHaveLength(500)
    expect(SEED_CENTRES.filter((c) => c.connectivity === 'offline')).toHaveLength(100)

    for (const c of SEED_CENTRES.slice(0, 20)) {
      expect(c.centreId).toMatch(SHARED_ID_PATTERNS.centreId)
    }
    for (const q of SEED_QUESTIONS.slice(0, 20)) {
      expect(q.id).toMatch(SHARED_ID_PATTERNS.questionId)
      expect(q.topicId).toMatch(SHARED_ID_PATTERNS.topicId)
      expect(q.setterId).toMatch(SHARED_ID_PATTERNS.setterId)
      expect(q.fingerprintHash).toMatch(SHARED_ID_PATTERNS.sha256Hex)
    }
  })

  it('parses official backend Question fixture and strips protected fields for students', () => {
    const mapped = fromBackendQuestion(officialQ)
    expect(mapped.id).toBe('Q0001')
    expect(mapped.setterId).toBe('S01')

    const studentView = fromBackendQuestionContent(officialQ.content, 1)
    expect('correctOptionIndex' in studentView).toBe(false)
    expect('setterId' in studentView).toBe(false)
    expect(STUDENT_EXAM_QUESTIONS[0].id).toMatch(SHARED_ID_PATTERNS.questionId)

    const roundTrip = toBackendQuestion(mapped)
    expect(roundTrip.schema_version).toBe('1.2.0')
    expect(roundTrip.content.question_id).toBe(roundTrip.protected.question_id)
  })

  it('round-trips FairnessReport against backend fixture & theta in [-1, 0, +1]', () => {
    const uiView = fromBackendFairnessReport(officialFairness)
    expect(uiView.abilityLevels).toEqual([-1.0, 0.0, 1.0])
    expect(uiView.passed).toBe(true)
    expect(uiView.observedMaxSpread).toBeLessThanOrEqual(0.5)

    const mappedOut = toBackendFairnessReport(SEED_FAIRNESS_REPORT, ['P0001', 'P0002', 'P0003'])
    expect(mappedOut.schema_version).toBe('1.2.0')
    expect(mappedOut.ability_levels).toEqual([-1.0, 0.0, 1.0])
    expect(mappedOut.spreads).toHaveLength(3)
  })

  it('maps Centre, TrusteeApproval, AuditEvent, LeakSubmission/Report, and ComplianceResult (R01..R28)', () => {
    const centre = toBackendCentre(SEED_CENTRES[0])
    expect(centre.centre_id).toBe('C001')
    expect(centre.credential_commitment).toMatch(SHARED_ID_PATTERNS.sha256Hex)

    const approval = toBackendTrusteeApproval(SEED_TRUSTEE_APPROVALS[0], 'EX-DEMO2026')
    expect(approval.trustee_id).toBe(1)
    expect(approval.decision).toBe('approve')

    const audit = toBackendAuditEvent(SEED_AUDIT_EVENTS[0])
    expect(audit.event_sha256).toMatch(SHARED_ID_PATTERNS.sha256Hex)
    expect(audit.prev_event_sha256).toMatch(SHARED_ID_PATTERNS.sha256Hex)

    const leakSub = toBackendLeakSubmission(
      'LK-0001',
      'EX-DEMO2026',
      SEED_QUESTIONS.slice(0, 20).map((q) => q.stem)
    )
    expect(leakSub.items).toHaveLength(20)

    const leakRep = toBackendLeakReport(SEED_FORENSIC_REPORTS[0], 'EX-DEMO2026')
    expect(leakRep.schema_version).toBe('1.2.0')
    expect(leakRep.score_kind).toBe('heuristic_score')
    expect(leakRep.paper_attributions.length).toBeLessThanOrEqual(3)
    for (const a of [...leakRep.paper_attributions, ...(leakRep.setter_attributions ?? [])]) {
      // v1.2.0: uncalibrated ranking scores only; no probability or credible interval is published
      expect(a.score_kind).toBe('heuristic_score')
      expect(a.heuristic_score?.calibration_status).toBe('uncalibrated')
      expect(a).not.toHaveProperty('posterior')
      expect(a).not.toHaveProperty('credible_interval')
      expect(a.calibrated_posterior ?? null).toBeNull()
    }

    const compliance = toBackendComplianceResult(SEED_COMPLIANCE_CHECKS, 'EX-DEMO2026')
    expect(compliance.checks).toHaveLength(28)
    expect(compliance.overall_status).toBe('pending')
  })
})
