import type {
  AuditAction,
  AuditEvent as BackendAuditEvent,
  Centre as BackendCentre,
  CheckStatus,
  ComplianceResult as BackendComplianceResult,
  EncryptedPackage as BackendEncryptedPackage,
  FairnessReport as BackendFairnessReport,
  LeakReport as BackendLeakReport,
  LeakSubmission as BackendLeakSubmission,
  OptionLabel,
  Paper as BackendPaper,
  Question as BackendQuestion,
  QuestionContent as BackendQuestionContent,
  TrusteeApproval as BackendTrusteeApproval,
} from '@/types/generated/backendSchemas'
import type {
  AbilityLevel,
  AuditEventView,
  ComplianceCheckView,
  ExamCentre,
  FairnessReportView,
  ForensicInvestigationReport,
  PaperSummary,
  QuestionItem,
  StudentQuestionView,
  TopicId,
  TrusteeApprovalView,
} from '@/types/generated/frontendProposals'

/** Must equal backend SCHEMA_VERSION (backend/schemas/common.py); regenerate types on change. */
export const CONTRACT_SCHEMA_VERSION = '1.2.0' as const

const LABELS: OptionLabel[] = ['A', 'B', 'C', 'D']

const TOPIC_NAMES: Record<TopicId, string> = {
  T01: 'Algorithms & Complexity',
  T02: 'Computer Architecture',
  T03: 'Operating Systems',
  T04: 'Database Systems',
  T05: 'Computer Networks',
  T06: 'Discrete Mathematics',
  T07: 'Probability & Statistics',
  T08: 'Cryptography & Security',
  T09: 'Distributed Systems',
  T10: 'Software Engineering',
}

export const SHARED_ID_PATTERNS = {
  examId: /^EX-[A-Z0-9]{2,12}$/,
  topicId: /^T(0[1-9]|10)$/,
  setterId: /^S(0[1-9]|[1-3][0-9]|40)$/,
  questionId: /^Q[0-9]{4}$/,
  paperId: /^P[0-9]{4}$/,
  centreId: /^C[0-9]{3}$/,
  sha256Hex: /^[0-9a-f]{64}$/,
  utcTimestamp: /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/,
} as const

export function toSha256Hex(seed: string): string {
  let h1 = 0x811c9dc5
  let h2 = 0x9e3779b9
  const chars: string[] = []
  for (let i = 0; i < 64; i += 1) {
    const code = seed.charCodeAt(i % Math.max(1, seed.length)) + i * 17
    h1 = ((h1 ^ code) * 16777619) >>> 0
    h2 = ((h2 + code) ^ (h1 >>> 5)) >>> 0
    chars.push(((h1 + h2 + i) & 0xf).toString(16))
  }
  return chars.join('')
}

export function toBackendQuestion(item: QuestionItem): BackendQuestion {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    content: {
      schema_version: CONTRACT_SCHEMA_VERSION,
      question_id: item.id,
      topic_id: item.topicId,
      stem: item.stem,
      options: item.options.map((text, idx) => ({
        schema_version: CONTRACT_SCHEMA_VERSION,
        label: LABELS[idx] ?? 'A',
        text,
      })),
    },
    protected: {
      schema_version: CONTRACT_SCHEMA_VERSION,
      question_id: item.id,
      setter_id: item.setterId,
      correct_option: LABELS[item.correctOptionIndex] ?? 'A',
      difficulty: item.difficultyB,
      content_sha256: item.fingerprintHash,
    },
  }
}

export function fromBackendQuestionContent(
  content: BackendQuestionContent,
  questionNumber: number
): StudentQuestionView {
  const ordered = LABELS.map(
    (label) => content.options.find((o) => o.label === label)?.text ?? ''
  ) as [string, string, string, string]
  const sectionIndex = Math.floor((questionNumber - 1) / 6)
  return {
    id: content.question_id,
    topicId: content.topic_id as TopicId,
    sectionIndex,
    sectionName:
      sectionIndex === 0
        ? 'Section A: Core Systems'
        : sectionIndex === 1
          ? 'Section B: Analytical & Math'
          : 'Section C: Security & Architecture',
    questionNumber,
    stem: content.stem,
    options: ordered,
  }
}

export function fromBackendQuestion(
  q: BackendQuestion,
  setterName?: string
): QuestionItem {
  const ordered = LABELS.map(
    (label) => q.content.options.find((o) => o.label === label)?.text ?? ''
  ) as [string, string, string, string]
  const topicId = q.content.topic_id as TopicId
  return {
    id: q.content.question_id,
    examId: 'EX-DEMO2026',
    topicId,
    topicName: TOPIC_NAMES[topicId] ?? topicId,
    setterId: q.protected.setter_id,
    setterName: setterName ?? `Synthetic Setter ${q.protected.setter_id}`,
    stem: q.content.stem,
    options: ordered,
    correctOptionIndex: Math.max(0, LABELS.indexOf(q.protected.correct_option)),
    difficultyB: q.protected.difficulty,
    status: 'approved',
    createdAt: '2026-12-10T09:00:00Z',
    updatedAt: '2026-12-10T09:00:00Z',
    fingerprintHash: q.protected.content_sha256,
  }
}

export function toBackendPaper(
  paper: PaperSummary,
  questionIds: string[],
  seed = 42
): BackendPaper {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    paper_id: paper.paperId,
    exam_id: paper.examId,
    status: paper.status,
    question_ids: questionIds,
    topic_counts: paper.topicCounts,
    setter_counts: paper.setterCounts,
    generator_version: 'ghostforge-mock-1.0',
    generation_seed: seed,
    paper_sha256: paper.fingerprintHash,
  }
}

export function toBackendFairnessReport(
  view: FairnessReportView,
  paperIds: string[]
): BackendFairnessReport {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    report_id: view.reportId,
    exam_id: view.examId,
    generated_at: view.generatedAt,
    paper_ids: paperIds,
    ability_levels: view.abilityLevels,
    max_allowed_spread: view.maxPermittedSpread,
    spreads: view.curves.map((c) => ({
      schema_version: CONTRACT_SCHEMA_VERSION,
      ability: c.theta,
      min_expected_score: c.minExpectedScore,
      max_expected_score: c.maxExpectedScore,
      spread: Number((c.maxExpectedScore - c.minExpectedScore).toFixed(4)),
    })),
    expected_scores: [],
    max_setter_questions_in_any_paper: view.maxSetterQuestions,
    max_question_reuse: view.maxQuestionReuse,
    max_pairwise_overlap: view.maxPairwiseOverlap,
    mean_pairwise_overlap: view.meanPairwiseOverlap,
    all_constraints_satisfied: view.constraintViolations.length === 0,
    passed: view.passed,
    notes: ['SYNTHETIC fixture values; not computed from a real bank.'],
  }
}

export function fromBackendFairnessReport(report: BackendFairnessReport): FairnessReportView {
  const curves = report.spreads.map((s) => {
    const mean = Number(((s.min_expected_score + s.max_expected_score) / 2).toFixed(2))
    return {
      theta: s.ability as AbilityLevel,
      minExpectedScore: s.min_expected_score,
      maxExpectedScore: s.max_expected_score,
      meanExpectedScore: mean,
      spread: s.spread,
      paperA: s.min_expected_score,
      paperB: mean,
      paperC: s.max_expected_score,
    }
  })
  const observedMaxSpread = Math.max(0, ...report.spreads.map((s) => s.spread))
  return {
    reportId: report.report_id,
    examId: report.exam_id,
    generatedAt: report.generated_at,
    isDemonstrationData: true,
    maxPermittedSpread: report.max_allowed_spread ?? 0.5,
    observedMaxSpread: Number(observedMaxSpread.toFixed(2)),
    passed: report.passed,
    abilityLevels: (report.ability_levels ?? [-1.0, 0.0, 1.0]) as AbilityLevel[],
    curves,
    outlierPaperIds: report.passed ? [] : report.paper_ids.slice(0, 3),
    meanPairwiseOverlap: report.mean_pairwise_overlap,
    maxPairwiseOverlap: report.max_pairwise_overlap,
    maxQuestionReuse: report.max_question_reuse,
    maxSetterQuestions: report.max_setter_questions_in_any_paper,
    constraintViolations: report.passed
      ? []
      : [
          {
            paperId: report.paper_ids[0] ?? 'P0001',
            rule: 'RASCH_SPREAD_LIMIT',
            detail: `Observed spread ${observedMaxSpread.toFixed(2)} exceeds max_allowed_spread ${report.max_allowed_spread ?? 0.5}.`,
            severity: 'critical',
          },
        ],
  }
}

export function toBackendCentre(centre: ExamCentre): BackendCentre {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    centre_id: centre.centreId,
    name: centre.name,
    region: centre.region,
    connectivity_at_release: centre.connectivity === 'offline' ? 'offline' : 'online',
    x25519_public_key_b64: 'FdzAGHIBuwdaquDOa09TIJcDHQmi8A5osLylWZHXax4=',
    ed25519_verify_key_b64: '1FyDJjoax5TNi0UZRSpm3zfqgmjtDdMrXOjqyUmmZDE=',
    credential_commitment: toSha256Hex(`cred-${centre.centreId}`),
  }
}

export function toBackendTrusteeApproval(
  approval: TrusteeApprovalView,
  examId: string
): BackendTrusteeApproval {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    approval_id: `TA-${approval.trusteeId}`,
    exam_id: examId,
    trustee_id: approval.trusteeId,
    decision: approval.decision === 'reject' ? 'reject' : 'approve',
    scope_centre_ids: 'ALL',
    statement_sha256: approval.statementSha256 ?? toSha256Hex(`stmt-${examId}-${approval.trusteeId}`),
    signed_at: approval.decidedAt ?? new Date().toISOString(),
    trustee_key_id: `trustee-${approval.trusteeId}-ed25519-fixture`,
    signature_b64: 'PRszcwZxyXnEYKBqZduQmLKtcmb7iqhsjuOcRLx0g6+CYjJXu1jG9nz8tNzLwR1pXMu+V2njy+7dKD4XqwfsKg==',
  }
}

export function toBackendAuditEvent(ev: AuditEventView): BackendAuditEvent {
  const validActions = new Set<AuditAction>([
    'question_bank_loaded',
    'papers_generated',
    'fairness_verified',
    'selection_committed',
    'assignments_frozen',
    'package_encrypted',
    'package_distributed',
    'trustee_approved',
    'trustee_rejected',
    'time_factor_published',
    'release_online',
    'release_offline_token_issued',
    'package_decrypted',
    'decrypt_rejected',
    'leak_investigated',
    'compliance_run',
  ])
  const action: AuditAction = validActions.has(ev.action as AuditAction)
    ? (ev.action as AuditAction)
    : 'compliance_run'

  const actorType =
    ev.actorRole === 'trustee'
      ? 'trustee'
      : ev.actorRole === 'centre_admin'
        ? 'centre'
        : ev.actorRole === 'security_ops'
          ? 'investigator'
          : 'central'

  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    event_id: ev.eventId,
    sequence: ev.sequence,
    timestamp: ev.timestamp,
    exam_id: ev.examId,
    actor_type: actorType,
    actor_id: ev.actorId,
    action,
    subject_ids: [ev.entityId],
    payload_sha256: toSha256Hex(`${ev.eventId}:${ev.detail}`),
    prev_event_sha256: ev.prevEventHash,
    event_sha256: ev.illustrativeHash,
    signature_b64: null,
  }
}

export function toBackendLeakSubmission(
  leakId: string,
  examId: string,
  items: string[],
  sourceDescription = ''
): BackendLeakSubmission {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    leak_id: leakId,
    exam_id: examId,
    received_at: new Date().toISOString(),
    source_description: sourceDescription,
    items,
  }
}

export function toBackendLeakReport(report: ForensicInvestigationReport, examId: string): BackendLeakReport {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    report_id: report.investigationId,
    leak_id: report.leakId,
    exam_id: examId,
    generated_at: report.createdAt,
    num_items: report.extractedCount,
    item_matches: report.items.map((item) => ({
      schema_version: CONTRACT_SCHEMA_VERSION,
      item_index: item.itemIndex - 1,
      match_type: item.matchType,
      question_id: item.matchedQuestionId ?? null,
      similarity: item.similarityScore,
      estimated_word_edit_fraction: item.estimatedWordEditFraction ?? null,
    })),
    estimated_decoy_fraction: report.estimatedDecoyFraction,
    source_class: report.sourceClassification,
    paper_attributions: report.paperHypotheses.slice(0, 3).map((h) => ({
      schema_version: CONTRACT_SCHEMA_VERSION,
      paper_id: h.paperId,
      centre_ids: h.centreIds,
      matched_question_count: h.matchedCount,
      unique_evidence_count: h.uniqueEvidenceCount,
      // Schema v1.2.0 (D046): GhostTrace scores are uncalibrated heuristic rankings, never posteriors.
      score_kind: 'heuristic_score' as const,
      heuristic_score: {
        value: h.posteriorProbability,
        method: 'GhostTrace tempered-softmax ranking (uncalibrated)',
        calibration_status: 'uncalibrated' as const,
      },
    })),
    setter_attributions: report.setterHypotheses.map((s) => ({
      schema_version: CONTRACT_SCHEMA_VERSION,
      setter_id: s.setterId,
      matched_question_count: s.matchedQuestionCount,
      score_kind: 'heuristic_score' as const,
      heuristic_score: {
        value: s.posteriorProbability,
        method: 'GhostTrace setter ranking (uncalibrated)',
        calibration_status: 'uncalibrated' as const,
      },
    })),
    score_kind: 'heuristic_score',
    overall_confidence: report.overallConfidence,
    method: 'SYNTHETIC GhostTrace frontend mock',
    limitations: report.evidenceLimitations,
    evidence_sha256: report.evidenceHash,
  }
}

export function toBackendComplianceResult(
  checks: ComplianceCheckView[],
  examId: string,
  runId = 'CR-0001'
): BackendComplianceResult {
  const statuses = new Set<CheckStatus>(checks.map((c) => c.status))
  const overall: CheckStatus = statuses.has('fail')
    ? 'fail'
    : statuses.has('pending')
      ? 'pending'
      : 'pass'

  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    run_id: runId,
    exam_id: examId,
    generated_at: new Date().toISOString(),
    checks: checks.map((c) => ({
      schema_version: CONTRACT_SCHEMA_VERSION,
      requirement_id: c.checkId,
      description: c.requirement,
      status: c.status,
      measured_value: c.measuredValue,
      threshold: c.threshold,
      evidence: c.evidenceSummary,
      test_ref: c.testRef,
    })),
    overall_status: overall,
  }
}

export function toBackendEncryptedPackage(
  pkg: {
    packageId: string
    examId: string
    centreId: string
    paperId: string
    releaseAt: string
    ciphertextSha256: string
    createdAt: string
  }
): BackendEncryptedPackage {
  return {
    schema_version: CONTRACT_SCHEMA_VERSION,
    context: {
      schema_version: CONTRACT_SCHEMA_VERSION,
      exam_id: pkg.examId,
      centre_id: pkg.centreId,
      paper_id: pkg.paperId,
      release_at: pkg.releaseAt,
      package_id: pkg.packageId,
    },
    algorithm: 'AES-256-GCM',
    kdf: 'HKDF-SHA256',
    ephemeral_x25519_public_b64: 'FmQZO6oXdxEn8docE+T50QgsHjFYJ8YNiN/VyXfkB5w=',
    hkdf_salt_b64: 'ExY+/QAdln2QKIFOktuxo25Ufmu2wUjI8mMf7nXxdDY=',
    nonce_b64: 'ssEk3YYcEg+mXLo9',
    ciphertext_b64: 'j/45X5HMWYMpHzKy0ZX0NnQNvtHlM8KjZTqFBp5sk5MQKim/68q23iVPxYnLmDl4',
    ciphertext_sha256: pkg.ciphertextSha256,
    trustee_share_commitments: {
      '1': toSha256Hex(`${pkg.packageId}-t1`),
      '2': toSha256Hex(`${pkg.packageId}-t2`),
      '3': toSha256Hex(`${pkg.packageId}-t3`),
      '4': toSha256Hex(`${pkg.packageId}-t4`),
      '5': toSha256Hex(`${pkg.packageId}-t5`),
    },
    time_factor_commitment: toSha256Hex(`time-${pkg.examId}`),
    signer_key_id: 'central-ed25519-fixture',
    signature_b64: 'oDEfS+/Ph9SnRkABDbPc5xt0zJPMN0uYNFWK0mnuKXGmwxwWJFGu1CV9QaZAiXstTYbo95//rQsyuSaisq50hw==',
    created_at: pkg.createdAt,
  }
}
