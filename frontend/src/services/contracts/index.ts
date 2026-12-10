import type {
  ApprovalDecision,
  AuditEventView,
  AuthMethod,
  AuthSession,
  AuthUser,
  ComplianceCheckView,
  EncryptedPackageView,
  ExamCentre,
  ExamConfig,
  FairnessReportView,
  ForensicInvestigationReport,
  IncidentEventType,
  IncidentStatus,
  OtpChallenge,
  PaperSummary,
  QuestionItem,
  ReleaseState,
  RoleId,
  SecurityIncident,
  StudentExamSession,
  StudentQuestionView,
  TerminalNode,
  WatermarkPayload,
} from '@/types/generated/contracts'

export interface AuthService {
  resolveAccount(identifier: string): Promise<AuthUser>
  validateCredential(userId: string, secret: string): Promise<{ ok: boolean; remainingAttempts: number }>
  completeLogin(userId: string, verifiedFactors: AuthMethod[]): Promise<AuthSession>
  reauthenticate(session: AuthSession, secret: string): Promise<AuthSession>
  logout(session: AuthSession | null): Promise<void>
}

export interface OtpService {
  issueOtp(identifier: string): Promise<OtpChallenge>
  verifyOtp(challengeId: string, code: string): Promise<{ ok: boolean; reason?: string; attemptsRemaining: number }>
}

export interface BiometricProvider {
  verifySimulatedFace(userId: string, simulateFailure?: boolean): Promise<{ ok: boolean; confidence: number; note: string; isSimulated: true }>
  verifySimulatedFingerprint(userId: string, simulateFailure?: boolean): Promise<{ ok: boolean; sensorNote: string; isSimulated: true }>
  verifySimulatedAadhaar(userId: string, syntheticRef: string, otpCode: string): Promise<{ ok: boolean; maskedRef: string; note: string; isSimulated: true }>
}

export interface PaperGenerationService {
  getQuestions(session: AuthSession): Promise<QuestionItem[]>
  createQuestion(
    session: AuthSession,
    input: Pick<QuestionItem, 'topicId' | 'stem' | 'options' | 'correctOptionIndex' | 'difficultyB'>
  ): Promise<QuestionItem>
  submitQuestionForReview(session: AuthSession, questionId: string): Promise<QuestionItem>
  runGeneration(session: AuthSession, simulateFairnessFailure?: boolean): Promise<{ papers: PaperSummary[]; fairness: FairnessReportView }>
  getPapers(session: AuthSession): Promise<PaperSummary[]>
}

export interface FairnessService {
  getFairnessReport(session: AuthSession): Promise<FairnessReportView>
}

export interface CentreService {
  listCentres(session: AuthSession): Promise<ExamCentre[]>
  getCentreTerminals(session: AuthSession, centreId: string): Promise<TerminalNode[]>
}

export interface TrusteeService {
  getReleaseState(session: AuthSession): Promise<ReleaseState>
  castDecision(
    session: AuthSession,
    decision: ApprovalDecision,
    comment?: string
  ): Promise<ReleaseState>
}

export interface ReleaseService {
  listPackages(session: AuthSession): Promise<EncryptedPackageView[]>
  attemptOnlineRelease(session: AuthSession, centreId?: string): Promise<{ ok: boolean; message: string; releaseState: ReleaseState }>
  issueOfflineReleaseToken(session: AuthSession, centreId: string): Promise<{ ok: boolean; token?: string; message: string }>
  setScheduledReleaseTime(session: AuthSession, isoTime: string): Promise<ExamConfig>
}

export interface ExaminationService {
  getStudentSession(session: AuthSession): Promise<StudentExamSession>
  completeVerificationAndChecks(session: AuthSession, sessionId: string, action: 'identity' | 'device' | 'declaration'): Promise<StudentExamSession>
  startExam(session: AuthSession, sessionId: string): Promise<StudentExamSession>
  getExamQuestions(session: AuthSession, sessionId: string): Promise<StudentQuestionView[]>
  saveAnswer(session: AuthSession, sessionId: string, questionId: string, optionIndex: number | null, markForReview?: boolean): Promise<StudentExamSession>
  submitExam(session: AuthSession, sessionId: string): Promise<StudentExamSession>
  suspendSession(session: AuthSession, targetSessionId: string, reason: string): Promise<StudentExamSession>
  authorizeRecovery(session: AuthSession, targetSessionId: string, note: string): Promise<StudentExamSession>
  resumeAfterRecovery(session: AuthSession, targetSessionId: string): Promise<StudentExamSession>
}

export interface IncidentService {
  listIncidents(session: AuthSession): Promise<SecurityIncident[]>
  reportIncident(
    session: AuthSession,
    input: {
      centreId: string
      hallId: string
      terminalId: string
      sessionId: string
      eventType: IncidentEventType
      detectionMethod: SecurityIncident['detectionMethod']
      availableEvidence: string
    }
  ): Promise<SecurityIncident>
  updateIncidentStatus(
    session: AuthSession,
    incidentId: string,
    status: IncidentStatus,
    note: string
  ): Promise<SecurityIncident>
}

export interface ForensicService {
  listInvestigations(session: AuthSession): Promise<ForensicInvestigationReport[]>
  submitLeakInvestigation(
    session: AuthSession,
    input: { title: string; sourceDocumentName: string; rawText: string; isSimulatedExtraction: boolean }
  ): Promise<ForensicInvestigationReport>
  markNeedsReview(session: AuthSession, investigationId: string): Promise<ForensicInvestigationReport>
}

export interface UserService {
  listUsers(session: AuthSession): Promise<AuthUser[]>
  updateUserRole(session: AuthSession, userId: string, role: RoleId): Promise<AuthUser>
  toggleUserStatus(session: AuthSession, userId: string, status: AuthUser['status']): Promise<AuthUser>
}

export interface AuditService {
  listAuditEvents(session: AuthSession): Promise<AuditEventView[]>
}

export interface ComplianceService {
  listChecks(session: AuthSession): Promise<ComplianceCheckView[]>
}

export interface WatermarkService {
  generatePayload(input: Omit<WatermarkPayload, 'signatureStatus' | 'token'>): WatermarkPayload
  verifyPayloadToken(token: string): { validFormat: boolean; signatureStatus: 'unsigned_demo'; decodedSummary: string }
}

export interface ServiceRegistry {
  auth: AuthService
  otp: OtpService
  biometric: BiometricProvider
  generation: PaperGenerationService
  fairness: FairnessService
  centres: CentreService
  trustee: TrusteeService
  release: ReleaseService
  exam: ExaminationService
  incidents: IncidentService
  forensic: ForensicService
  users: UserService
  audit: AuditService
  compliance: ComplianceService
  watermark: WatermarkService
}
