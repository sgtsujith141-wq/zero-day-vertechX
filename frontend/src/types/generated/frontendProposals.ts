/**
 * FRONTEND-PROPOSED CONTRACTS (Not yet in backend/schemas/models.py v1.0.0)
 *
 * These types govern authentication, GhostID biometrics, GhostKill student exam
 * sessions, GhostSignal incidents, and GhostOptics/GhostMark client deterrence.
 * They remain isolated from official backend contracts until Member 1 approves
 * and exports their JSON Schemas.
 */

import type {
  ApprovalDecision,
  AuditAction,
  CheckStatus,
  ConnectivityStatus,
  LeakItemMatchType,
  LeakSourceClass,
} from '@/types/generated/backendSchemas'

export type RoleId =
  | 'super_admin'
  | 'exam_authority'
  | 'paper_setter'
  | 'trustee'
  | 'centre_admin'
  | 'security_ops'
  | 'candidate'

export type SecurityCapability = 'forensics' | 'audit' | 'operations'

export type Permission =
  | 'platform:configure'
  | 'users:read'
  | 'users:manage'
  | 'roles:inspect'
  | 'roles:assign'
  | 'policies:manage'
  | 'system:health'
  | 'system:diagnostics'
  | 'exam:configure'
  | 'exam:workflow'
  | 'paper:generate'
  | 'paper:read_summary'
  | 'fairness:read'
  | 'fairness:export'
  | 'question:create_own'
  | 'question:read_own'
  | 'question:submit_own'
  | 'trustee:review'
  | 'trustee:approve'
  | 'release:monitor'
  | 'release:execute'
  | 'centre:read_all'
  | 'centre:read_own'
  | 'centre:manage_own'
  | 'hall:monitor'
  | 'session:verify_identity'
  | 'session:suspend'
  | 'session:recover'
  | 'exam:take'
  | 'incident:create'
  | 'incident:read_centre'
  | 'incident:read_all'
  | 'incident:manage'
  | 'forensic:investigate'
  | 'forensic:export'
  | 'ghostoptics:lab'
  | 'ghostmark:verify'
  | 'audit:read'
  | 'audit:export'
  | 'compliance:read'

export type AuthMethod =
  | 'password'
  | 'otp'
  | 'pin'
  | 'aadhaar_sim'
  | 'recovery_code'

export interface AuthPolicy {
  requiredFactors: AuthMethod[]
  allowRecoveryCode: boolean
  maxOtpAttempts: number
  otpTtlSeconds: number
  resendCooldownSeconds: number
  sessionTtlMinutes: number
  requireReauthForSensitive: boolean
}

export type AccountStatus = 'active' | 'suspended' | 'locked'

export interface AuthUser {
  id: string
  username: string
  email: string
  mobile: string
  displayName: string
  role: RoleId
  securityCapabilities?: SecurityCapability[]
  status: AccountStatus
  assignedCentreId?: string
  assignedHallId?: string
  assignedExamId?: string
  assignedSetterId?: string
  assignedTrusteeNumber?: 1 | 2 | 3 | 4 | 5
  syntheticAadhaarRef?: string
  registeredDeviceId?: string
  authPolicy: AuthPolicy
  lastLoginAt?: string
  failedAttempts: number
  lockedUntil?: string
}

export interface AuthSession {
  sessionId: string
  user: AuthUser
  issuedAt: string
  expiresAt: string
  verifiedFactors: AuthMethod[]
  reauthenticatedAt?: string
  /** false for sessions issued by the live backend (/api/v1/auth/login or a centre server). */
  isSimulated: boolean
}

export interface OtpChallenge {
  challengeId: string
  identifier: string
  maskedDestination: string
  demoCode: string
  expiresAt: string
  resendAvailableAt: string
  attemptsRemaining: number
  verified: boolean
}

export type TopicId = 'T01' | 'T02' | 'T03' | 'T04' | 'T05' | 'T06' | 'T07' | 'T08' | 'T09' | 'T10'

export interface TopicRequirement {
  topicId: TopicId
  topicName: string
  targetBankQuestions: number
  currentBankQuestions: number
  questionsPerPaper: number
}

export interface QuestionItem {
  id: string
  examId: string
  topicId: TopicId
  topicName: string
  setterId: string
  setterName: string
  stem: string
  options: [string, string, string, string]
  correctOptionIndex: number
  difficultyB: number
  status: 'draft' | 'submitted' | 'approved' | 'rejected'
  createdAt: string
  updatedAt: string
  fingerprintHash: string
}

export interface StudentQuestionView {
  id: string
  topicId: TopicId
  sectionIndex: number
  sectionName: string
  questionNumber: number
  stem: string
  options: [string, string, string, string]
}

export interface PaperSummary {
  paperId: string
  examId: string
  questionCount: number
  topicCounts: Record<TopicId, number>
  setterCounts: Record<string, number>
  maxSetterContribution: number
  meanDifficulty: number
  expectedScoreSpread: number
  constraintCompliant: boolean
  fingerprintHash: string
  assignedCentreCount: number
  status: 'candidate' | 'selected' | 'discarded'
}

export type ExamLifecycleState =
  | 'DRAFT'
  | 'GENERATED'
  | 'ALLOCATED'
  | 'SELECTED'
  | 'FROZEN'
  | 'DISTRIBUTED'
  | 'RELEASED'
  | 'CLOSED'

export interface ExamConfig {
  examId: string
  title: string
  code: string
  lifecycleState?: ExamLifecycleState
  scheduledReleaseAt: string
  examStartAt: string
  durationMinutes: number
  targetQuestions: number
  targetSetters: number
  targetTopics: number
  targetCandidatePapers: number
  targetCentres: number
  papersPerCentre: number
  questionsPerPaper: number
  questionsPerTopic: number
  maxQuestionsPerSetter: number
  trusteeCount: number
  trusteeQuorum: number
  maxExpectedScoreSpread: number
}

export type AbilityLevel = -1.0 | 0.0 | 1.0

export interface RaschCurvePoint {
  theta: AbilityLevel
  minExpectedScore: number
  maxExpectedScore: number
  meanExpectedScore: number
  spread: number
  paperA: number
  paperB: number
  paperC: number
}

export interface FairnessReportView {
  reportId: string
  examId: string
  generatedAt: string
  isDemonstrationData: boolean
  maxPermittedSpread: number
  observedMaxSpread: number
  passed: boolean
  abilityLevels: AbilityLevel[]
  curves: RaschCurvePoint[]
  outlierPaperIds: string[]
  meanPairwiseOverlap: number
  maxPairwiseOverlap: number
  maxQuestionReuse: number
  maxSetterQuestions: number
  constraintViolations: Array<{
    paperId: string
    rule: string
    detail: string
    severity: 'warning' | 'critical'
  }>
}

export interface EncryptedPackageView {
  packageId: string
  examId: string
  centreId: string
  paperId: string
  merkleRoot: string
  merkleProofSample: string[]
  ciphertextSha256: string
  byteSize: number
  integrityStatus: 'verified' | 'corrupted' | 'pending'
  commitmentStatus: 'committed' | 'pending'
  releaseMode: 'online' | 'offline_token'
  createdAt: string
}

export interface TrusteeApprovalView {
  trusteeId: 1 | 2 | 3 | 4 | 5
  trusteeUserId: string
  trusteeName: string
  organization: string
  decision: ApprovalDecision | 'pending'
  decidedAt?: string
  comment?: string
  shareCommitmentRef: string
  statementSha256?: string
}

export interface ReleaseEvidenceSummary {
  assigned: number
  distributed: number
  tokensIssued: number
  decryptionConfirmed: number
  decryptionUnconfirmed: number
  decryptionRejected: number
  candidateSessionStarted: number
}

export interface AuditIntegrityStatus {
  chainStatus: 'verified' | 'invalid' | 'unverified'
  signatureValid: boolean
  checkpointStatus: 'verified' | 'mismatch' | 'checkpoint_unavailable'
  anchorStatus: 'verified' | 'mismatch' | 'blockchain_unavailable' | 'not_anchored' | 'not_configured'
  syncStatus: 'local' | 'synced' | 'synchronization_pending' | 'no_events'
}

export interface ForensicEarlyAccessGrant {
  grantId: string
  examId: string
  incidentId: string
  reason: string
  expiresAt: string
  scopes: string[]
}

export interface EvidenceRecord {
  evidenceId: string
  examId: string
  incidentId?: string
  originalName: string
  mediaType: string
  sha256: string
  textSha256?: string
  uploadedAt: string
  extractionStatus: 'ok' | 'ocr_required' | 'rejected'
  extractionReason?: string
  flags: string[]
  isDerived: boolean
  parentEvidenceId?: string
  integrityVerified: boolean
  custodyEntries: Array<{ timestamp: string; actor: string; action: string }>
}

export interface ReleaseState {
  examId: string
  scheduledReleaseAt: string
  quorumRequired: number
  approvals: TrusteeApprovalView[]
  released: boolean
  releasedAt?: string
  lastAttemptError?: string
  offlineTokensIssued: number
  releaseEvidence: ReleaseEvidenceSummary
}

export type CentreConnectivity = ConnectivityStatus | 'degraded'

export interface TerminalNode {
  terminalId: string
  centreId: string
  hallId: string
  status: 'ready' | 'in_exam' | 'suspended' | 'offline'
  osProfile: 'win11-managed' | 'linux-restricted' | 'macos-dev'
  lastHeartbeatAt: string
  activeSessionId?: string
}

export interface ExamCentre {
  centreId: string
  name: string
  region: string
  city: string
  connectivity: CentreConnectivity
  examStatus: 'standby' | 'ready' | 'in_progress' | 'completed' | 'incident_hold'
  registeredTerminals: number
  activeSessions: number
  incidentCount: number
  releaseReady: boolean
  packageId: string
  assignedPaperIds: string[]
  selectedPaperId?: string
  merkleLeafSha256?: string
}

export type SecuritySessionState =
  | 'initializing'
  | 'verification_required'
  | 'ready'
  | 'active'
  | 'warning'
  | 'under_review'
  | 'suspended'
  | 'recovery_authorized'
  | 'resumed'
  | 'submitted'
  | 'expired'

export interface StudentExamSession {
  sessionId: string
  studentUserId: string
  candidateRef: string
  examId: string
  centreId: string
  hallId: string
  terminalId: string
  paperId: string
  securityState: SecuritySessionState
  identityVerified: boolean
  deviceChecked: boolean
  declarationAccepted: boolean
  startedAt?: string
  submittedAt?: string
  remainingSeconds: number
  answers: Record<string, number>
  markedForReview: string[]
  visitedQuestionIds: string[]
  lastSavedAt?: string
  warningCount: number
  suspensionReason?: string
  assistanceRequested: boolean
}

export type IncidentEventType =
  | 'suspected_external_phone'
  | 'unauthorized_application'
  | 'unexpected_focus_loss'
  | 'screen_sharing_violation'
  | 'external_display_connection'
  | 'device_integrity_failure'
  | 'network_interruption'
  | 'unauthorized_session_attempt'
  | 'repeated_auth_failure'
  | 'screenshot_policy_trigger'
  | 'assistance_request'

export type IncidentStatus = 'open' | 'acknowledged' | 'investigating' | 'escalated' | 'resolved'

export interface ChainOfCustodyEntry {
  timestamp: string
  actorId: string
  actorRole: RoleId
  action: string
  note: string
}

export interface SecurityIncident {
  incidentId: string
  timestamp: string
  examId: string
  centreId: string
  centreLocation: string
  hallId: string
  terminalId: string
  sessionId: string
  paperId?: string
  eventType: IncidentEventType
  detectionMethod: 'browser_policy' | 'invigilator_report' | 'simulated_sensor' | 'auth_guard'
  confidenceStatus: 'unverified_signal' | 'corroborated' | 'manual_review_required'
  availableEvidence: string
  externalDeviceId: 'Unavailable' | string
  gpsLocation: 'Unavailable' | string
  assignedInvestigatorId?: string
  status: IncidentStatus
  resolutionNotes?: string
  custodyHistory: ChainOfCustodyEntry[]
}

export interface ExtractedLeakItem {
  itemIndex: number
  extractedText: string
  matchedQuestionId?: string
  matchType: LeakItemMatchType
  similarityScore: number
  estimatedWordEditFraction?: number | null
}

export type ScoreKind = 'heuristic_score' | 'calibrated_posterior'

export interface HeuristicScore {
  scoreKind: 'heuristic_score'
  value: number
  calibrationStatus: 'uncalibrated'
  credibleInterval?: null
}

export interface CalibratedPosterior {
  scoreKind: 'calibrated_posterior'
  value: number
  calibrationStatus: 'calibrated'
  credibleInterval: [number, number]
}

export type ForensicScore = HeuristicScore | CalibratedPosterior

export interface PaperHypothesis {
  paperId: string
  centreIds: string[]
  posteriorProbability: number
  credibleInterval: [number, number] | null
  scoreKind?: ScoreKind
  calibrationStatus?: 'uncalibrated' | 'calibrated'
  matchedCount: number
  uniqueEvidenceCount: number
}

export interface SetterMemoryHypothesis {
  setterId: string
  setterName: string
  posteriorProbability: number
  scoreKind?: ScoreKind
  calibrationStatus?: 'uncalibrated' | 'calibrated'
  matchedQuestionCount: number
}

export interface ForensicNode {
  id: string
  type:
    | 'leak_submission'
    | 'question'
    | 'candidate_paper'
    | 'selected_paper'
    | 'centre'
    | 'setter'
    | 'session'
    | 'incident'
  label: string
  subtitle: string
  relationshipKind: 'established' | 'probabilistic'
  x: number
  y: number
}

export interface ForensicEdge {
  id: string
  source: string
  target: string
  label: string
  relationshipKind: 'established' | 'probabilistic'
}

export interface ForensicInvestigationReport {
  investigationId: string
  leakId: string
  title: string
  createdAt: string
  sourceDocumentName: string
  isSimulatedExtraction: boolean
  extractedCount: number
  items: ExtractedLeakItem[]
  sourceClassification: LeakSourceClass
  paperHypotheses: PaperHypothesis[]
  setterHypotheses: SetterMemoryHypothesis[]
  overallConfidence: number
  estimatedDecoyFraction: number
  evidenceLimitations: string[]
  evidenceHash: string
  exposedCentreIds: string[]
  status: 'completed' | 'needs_review'
  adapterMode?: string
  adapterSignature?: string
  evidenceBundleId?: string | null
  submissionEvidenceId?: string
  assignmentVerification?: 'verified' | 'invalid' | 'unavailable'
  scoreKind?: 'heuristic_score' | 'calibrated_posterior'
  graph: {
    nodes: ForensicNode[]
    edges: ForensicEdge[]
  }
}

export interface AuditEventView {
  eventId: string
  sequence: number
  timestamp: string
  examId: string
  actorId: string
  actorRole: RoleId
  action: AuditAction | string
  entityType: string
  entityId: string
  outcome: 'success' | 'denied' | 'warning'
  detail: string
  illustrativeHash: string
  prevEventHash: string
  verificationStatus: 'unverified_mock' | 'verified_backend'
}

export interface ComplianceCheckView {
  checkId: string
  category: string
  owner: string
  requirement: string
  status: CheckStatus
  measuredValue: string | null
  threshold: string | null
  evidenceSummary: string
  testRef: string | null
  lastEvaluatedAt: string
}

export type DeploymentMode = 'browser_dev' | 'native_secure_client' | 'restricted_exam_os'

export interface SecurityCapabilityReport {
  deploymentMode: DeploymentMode
  nativeEnforcementAvailable: boolean
  osAttestationAvailable: boolean
  fullscreenSupported: boolean
  clipboardRestricted: boolean
  visibilityDetectionActive: boolean
  limitations: string[]
}

export interface WatermarkPayload {
  examId: string
  centreId: string
  paperId: string
  sessionId: string
  terminalId?: string
  pageOrQuestionRef: string
  signatureStatus: 'unsigned_demo' | 'signed_backend'
  token: string
}
