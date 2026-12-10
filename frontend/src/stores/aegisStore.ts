import { create } from 'zustand'
import { AnswerOperationQueue } from '@/features/student/answerQueue'
import { SecurityEventPipeline } from '@/security/pipeline/securityEventPipeline'
import {
  DEMO_USERS,
  EXAM_CONFIG,
  SEED_AUDIT_EVENTS,
  SEED_CENTRES,
  SEED_COMPLIANCE_CHECKS,
  SEED_FAIRNESS_REPORT,
  SEED_FORENSIC_REPORTS,
  SEED_INCIDENTS,
  SEED_PACKAGES,
  SEED_PAPERS,
  SEED_QUESTIONS,
  SEED_RELEASE_STATE,
  SEED_STUDENT_SESSIONS,
  SEED_TERMINALS,
  TOPIC_REQUIREMENTS,
} from '@/mocks/fixtures/seedData'
import { toSha256Hex } from '@/types/mappers/contractMappers'
import type {
  AuditEventView,
  AuthSession,
  AuthUser,
  ComplianceCheckView,
  EncryptedPackageView,
  EvidenceRecord,
  ExamCentre,
  ExamConfig,
  FairnessReportView,
  ForensicEarlyAccessGrant,
  ForensicInvestigationReport,
  PaperSummary,
  QuestionItem,
  ReleaseState,
  RoleId,
  SecurityIncident,
  StudentExamSession,
  TerminalNode,
  TopicRequirement,
} from '@/types/generated/contracts'

export interface ToastMessage {
  id: string
  title: string
  description?: string
  tone: 'info' | 'success' | 'warning' | 'critical'
  createdAt: string
}

export interface AegisState {
  theme: 'dark'
  reducedMotion: boolean
  sidebarCollapsed: boolean
  mockLatencyMs: number

  session: AuthSession | null
  sessionExpiredFlag: boolean
  operatorToken: string | null // In-memory only for /local/v1/* X-Operator-Token; never persisted
  forensicGrants: ForensicEarlyAccessGrant[]
  evidenceRecords: EvidenceRecord[]

  users: AuthUser[]
  examConfig: ExamConfig
  topicRequirements: TopicRequirement[]
  questions: QuestionItem[]
  papers: PaperSummary[]
  fairnessReport: FairnessReportView
  centres: ExamCentre[]
  packages: EncryptedPackageView[]
  terminals: TerminalNode[]
  releaseState: ReleaseState
  studentSessions: StudentExamSession[]
  incidents: SecurityIncident[]
  forensicReports: ForensicInvestigationReport[]
  auditEvents: AuditEventView[]
  complianceChecks: ComplianceCheckView[]
  toasts: ToastMessage[]
  notifications: ToastMessage[]
  securityPipeline: SecurityEventPipeline
  answerQueue: AnswerOperationQueue

  setReducedMotion: (v: boolean) => void
  setSidebarCollapsed: (v: boolean) => void
  setMockLatencyMs: (ms: number) => void
  setSession: (session: AuthSession | null) => void
  markSessionExpired: () => void
  setOperatorToken: (token: string | null) => void
  addForensicGrant: (grant: ForensicEarlyAccessGrant) => void
  addEvidenceRecord: (record: EvidenceRecord) => void
  verifyEvidenceRecord: (evidenceId: string, actor: string) => void
  pushToast: (toast: Omit<ToastMessage, 'id' | 'createdAt'>) => void
  dismissToast: (id: string) => void
  clearNotifications: () => void
  appendAuditEvent: (
    actorId: string,
    actorRole: RoleId,
    action: string,
    entityType: string,
    entityId: string,
    outcome: 'success' | 'denied' | 'warning',
    detail: string
  ) => void
  resetDemoState: () => void
  /** Live deployment: drop every fixture-seeded field. Live pages read backend data only. */
  enterLiveMode: () => void
  liveMode: boolean
}

/** Official requirement constants (problem statement), not measured data. */
export const LIVE_EXAM_PLACEHOLDER: ExamConfig = {
  examId: '',
  title: 'No examination selected',
  code: '',
  scheduledReleaseAt: '',
  examStartAt: '',
  durationMinutes: 180,
  targetQuestions: 3000,
  targetSetters: 40,
  targetTopics: 10,
  targetCandidatePapers: 1500,
  targetCentres: 500,
  papersPerCentre: 3,
  questionsPerPaper: 90,
  questionsPerTopic: 9,
  maxQuestionsPerSetter: 6,
  trusteeCount: 5,
  trusteeQuorum: 3,
  maxExpectedScoreSpread: 0.5,
}

const EMPTY_FAIRNESS: FairnessReportView = {
  reportId: '',
  examId: '',
  generatedAt: '',
  isDemonstrationData: false,
  maxPermittedSpread: 0.5,
  observedMaxSpread: 0,
  passed: false,
  abilityLevels: [-1.0, 0.0, 1.0],
  curves: [],
  outlierPaperIds: [],
  meanPairwiseOverlap: 0,
  maxPairwiseOverlap: 0,
  maxQuestionReuse: 0,
  maxSetterQuestions: 0,
  constraintViolations: [],
}

const EMPTY_RELEASE: ReleaseState = {
  examId: '',
  scheduledReleaseAt: '',
  quorumRequired: 3,
  approvals: [],
  released: false,
  offlineTokensIssued: 0,
  releaseEvidence: {
    assigned: 0,
    distributed: 0,
    tokensIssued: 0,
    decryptionConfirmed: 0,
    decryptionUnconfirmed: 0,
    decryptionRejected: 0,
    candidateSessionStarted: 0,
  },
}

if (typeof window !== 'undefined') {
  window.localStorage.removeItem('aegis_ui_theme')
  document.documentElement.setAttribute('data-theme', 'dark')
}

export const useAegisStore = create<AegisState>((set, get) => ({
  theme: 'dark',
  reducedMotion: false,
  sidebarCollapsed: false,
  mockLatencyMs: 100,

  session: null,
  sessionExpiredFlag: false,
  operatorToken: null,
  forensicGrants: [],
  evidenceRecords: [
    {
      evidenceId: 'EVD-0001',
      examId: 'EX-DEMO2026',
      incidentId: 'INC-2026-0091',
      originalName: 'synthetic-leak-sample-20q.txt',
      mediaType: 'text/plain',
      sha256: toSha256Hex('EVD-0001-synthetic'),
      textSha256: toSha256Hex('EVD-0001-text'),
      uploadedAt: '2026-12-10T12:00:00Z',
      extractionStatus: 'ok',
      flags: ['text_layer_present'],
      isDerived: false,
      integrityVerified: true,
      custodyEntries: [
        { timestamp: '2026-12-10T12:00:00Z', actor: 'usr-forensic-01', action: 'evidence_uploaded' },
        { timestamp: '2026-12-10T12:01:00Z', actor: 'usr-forensic-01', action: 'integrity_verified' },
      ],
    },
    {
      evidenceId: 'EVD-0002',
      examId: 'EX-DEMO2026',
      incidentId: 'INC-2026-0091',
      originalName: 'encrypted-attachment-rejected.pdf',
      mediaType: 'application/pdf',
      sha256: toSha256Hex('EVD-0002-rejected'),
      uploadedAt: '2026-12-10T12:05:00Z',
      extractionStatus: 'rejected',
      extractionReason: 'encrypted_pdf_unsupported',
      flags: ['encrypted_pdf', 'parser_rejected'],
      isDerived: false,
      integrityVerified: true,
      custodyEntries: [
        { timestamp: '2026-12-10T12:05:00Z', actor: 'usr-forensic-01', action: 'evidence_uploaded' },
      ],
    },
  ],

  users: structuredClone(DEMO_USERS),
  examConfig: structuredClone(EXAM_CONFIG),
  topicRequirements: structuredClone(TOPIC_REQUIREMENTS),
  questions: structuredClone(SEED_QUESTIONS),
  papers: structuredClone(SEED_PAPERS),
  fairnessReport: structuredClone(SEED_FAIRNESS_REPORT),
  centres: structuredClone(SEED_CENTRES),
  packages: structuredClone(SEED_PACKAGES),
  terminals: structuredClone(SEED_TERMINALS),
  releaseState: structuredClone(SEED_RELEASE_STATE),
  studentSessions: structuredClone(SEED_STUDENT_SESSIONS),
  incidents: structuredClone(SEED_INCIDENTS),
  forensicReports: structuredClone(SEED_FORENSIC_REPORTS),
  auditEvents: structuredClone(SEED_AUDIT_EVENTS),
  complianceChecks: structuredClone(SEED_COMPLIANCE_CHECKS),
  toasts: [],
  notifications: [],
  answerQueue: new AnswerOperationQueue(),
  securityPipeline: new SecurityEventPipeline({
    dedupWindowMs: 5000,
    maxEventsPerMinute: 30,
    onAudit: (ev) => {
      useAegisStore
        .getState()
        .appendAuditEvent(
          ev.sessionId,
          'security_ops',
          `security_${ev.sourceModule.toLowerCase()}_${ev.category}`,
          'security_event',
          ev.eventId,
          ev.severity === 'critical' || ev.severity === 'high' ? 'warning' : 'success',
          `${ev.sourceModule}: ${ev.detail}`
        )
    },
  }),

  liveMode: false,
  enterLiveMode: () =>
    set({
      liveMode: true,
      users: [],
      examConfig: structuredClone(LIVE_EXAM_PLACEHOLDER),
      topicRequirements: [],
      questions: [],
      papers: [],
      fairnessReport: structuredClone(EMPTY_FAIRNESS),
      centres: [],
      packages: [],
      terminals: [],
      releaseState: structuredClone(EMPTY_RELEASE),
      studentSessions: [],
      incidents: [],
      forensicReports: [],
      auditEvents: [],
      complianceChecks: [],
      evidenceRecords: [],
      forensicGrants: [],
    }),

  setReducedMotion: (reducedMotion) => {
    if (typeof document !== 'undefined') {
      document.documentElement.setAttribute('data-reduced-motion', String(reducedMotion))
    }
    set({ reducedMotion })
  },
  setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),
  setMockLatencyMs: (mockLatencyMs) => set({ mockLatencyMs }),
  setSession: (session) =>
    set({
      session,
      sessionExpiredFlag: false,
      toasts: [],
      notifications: [],
      operatorToken: null,
    }),
  markSessionExpired: () =>
    set({
      session: null,
      sessionExpiredFlag: true,
      toasts: [],
      notifications: [],
      operatorToken: null,
    }),
  setOperatorToken: (operatorToken) => set({ operatorToken }),
  addForensicGrant: (grant) =>
    set((state) => ({ forensicGrants: [grant, ...state.forensicGrants] })),
  addEvidenceRecord: (record) =>
    set((state) => ({ evidenceRecords: [record, ...state.evidenceRecords] })),
  verifyEvidenceRecord: (evidenceId, actor) =>
    set((state) => ({
      evidenceRecords: state.evidenceRecords.map((ev) =>
        ev.evidenceId === evidenceId
          ? {
              ...ev,
              integrityVerified: true,
              custodyEntries: [
                ...ev.custodyEntries,
                {
                  timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
                  actor,
                  action: 'integrity_verified',
                },
              ],
            }
          : ev
      ),
    })),

  pushToast: (toast) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`
    const entry: ToastMessage = {
      ...toast,
      id,
      createdAt: new Date().toISOString(),
    }
    set((state) => ({
      toasts: [entry],
      notifications: [entry, ...state.notifications].slice(0, 20),
    }))
    if (typeof window !== 'undefined') {
      window.setTimeout(() => {
        set((state) => ({
          toasts: state.toasts.filter((t) => t.id !== id),
        }))
      }, 2800)
    }
  },

  dismissToast: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    })),

  clearNotifications: () => set({ notifications: [] }),

  appendAuditEvent: (actorId, actorRole, action, entityType, entityId, outcome, detail) =>
    set((state) => {
      const nextSeq = state.auditEvents.length + 1
      const eventId = `EV-${String(nextSeq).padStart(6, '0')}`
      const prevHash = state.auditEvents[0]?.illustrativeHash ?? '0'.repeat(64)
      const event: AuditEventView = {
        eventId,
        sequence: nextSeq,
        timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        examId: state.examConfig.examId,
        actorId,
        actorRole,
        action,
        entityType,
        entityId,
        outcome,
        detail,
        illustrativeHash: toSha256Hex(`${eventId}:${prevHash}:${detail}`),
        prevEventHash: prevHash,
        verificationStatus: 'unverified_mock',
      }
      return { auditEvents: [event, ...state.auditEvents] }
    }),

  resetDemoState: () => {
    if (get().liveMode) return // never reseed fixtures into a live deployment
    set({
      session: null,
      sessionExpiredFlag: false,
      users: structuredClone(DEMO_USERS),
      examConfig: structuredClone(EXAM_CONFIG),
      topicRequirements: structuredClone(TOPIC_REQUIREMENTS),
      questions: structuredClone(SEED_QUESTIONS),
      papers: structuredClone(SEED_PAPERS),
      fairnessReport: structuredClone(SEED_FAIRNESS_REPORT),
      centres: structuredClone(SEED_CENTRES),
      packages: structuredClone(SEED_PACKAGES),
      terminals: structuredClone(SEED_TERMINALS),
      releaseState: structuredClone(SEED_RELEASE_STATE),
      studentSessions: structuredClone(SEED_STUDENT_SESSIONS),
      incidents: structuredClone(SEED_INCIDENTS),
      forensicReports: structuredClone(SEED_FORENSIC_REPORTS),
      auditEvents: structuredClone(SEED_AUDIT_EVENTS),
      complianceChecks: structuredClone(SEED_COMPLIANCE_CHECKS),
      answerQueue: new AnswerOperationQueue(),
      toasts: [],
    })
  },
}))
