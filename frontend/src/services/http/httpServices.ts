import { getRuntimeConfig } from '@/services/config'
import type { ServiceRegistry } from '@/services/contracts'
import { mockServices } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'
import type {
  AuditEvent as BackendAuditEvent,
  Centre as BackendCentre,
  ComplianceResult as BackendComplianceResult,
} from '@/types/generated/backendSchemas'
import { toBackendTrusteeApproval } from '@/types/mappers/contractMappers'

export type ApiErrorCode =
  | 'unauthorized'
  | 'forbidden'
  | 'not_found'
  | 'conflict'
  | 'validation_error'
  | 'not_implemented'
  | 'service_unavailable'
  | 'timeout'
  | 'http_error'

export class ApiHttpError extends Error {
  readonly status: number
  readonly code: ApiErrorCode
  readonly detail: string
  readonly path: string
  readonly isTimeout: boolean

  constructor(params: { status: number; code: ApiErrorCode; detail: string; path: string; isTimeout?: boolean }) {
    super(`HTTP ${params.status} (${params.code}) at ${params.path}: ${params.detail}`)
    this.name = 'ApiHttpError'
    this.status = params.status
    this.code = params.code
    this.detail = params.detail
    this.path = params.path
    this.isTimeout = Boolean(params.isTimeout)
  }
}

export function classifyHttpStatus(status: number): ApiErrorCode {
  switch (status) {
    case 401:
      return 'unauthorized'
    case 403:
      return 'forbidden'
    case 404:
      return 'not_found'
    case 409:
      return 'conflict'
    case 422:
      return 'validation_error'
    case 501:
      return 'not_implemented'
    case 503:
      return 'service_unavailable'
    default:
      return 'http_error'
  }
}

/**
 * Live HTTP adapter aligned with docs/API_CONTRACTS.md & docs/FORENSIC_INTEGRATION.md.
 * Never silently falls back to mock data when VITE_DATA_MODE=live.
 */
async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const { apiBaseUrl } = getRuntimeConfig()
  let res: Response
  try {
    res = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
    })
  } catch (err) {
    const isAbort = err instanceof DOMException && err.name === 'AbortError'
    if (isAbort || (err instanceof Error && err.name === 'AbortError')) {
      throw new ApiHttpError({
        status: 408,
        code: 'timeout',
        detail: 'Request timed out or was cancelled; verify server job state before retrying.',
        path,
        isTimeout: true,
      })
    }
    throw err
  }
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    const code = classifyHttpStatus(res.status)
    const detail =
      res.status === 501
        ? `${path} is pending integration (${text || 'Not Implemented'}).`
        : res.status === 409
          ? text || 'Duplicate or conflicting state transition rejected by backend.'
          : res.status === 403
            ? text || 'Insufficient authorization or missing scoped forensic grant.'
            : res.status === 401
              ? text || 'Authentication token missing or expired.'
              : text || res.statusText
    throw new ApiHttpError({ status: res.status, code, detail, path })
  }
  return (await res.json()) as T
}

export interface LocalOperatorBridge {
  readonly mode: 'mock' | 'http'
  request<T>(path: string, init?: RequestInit): Promise<T>
  hasSessionToken(): boolean
}

export class MockLocalOperatorBridge implements LocalOperatorBridge {
  readonly mode = 'mock' as const
  hasSessionToken(): boolean {
    return Boolean(useAegisStore.getState().operatorToken)
  }
  async request<T>(path: string): Promise<T> {
    if (!this.hasSessionToken()) {
      throw new Error('Authorized X-Operator-Token required for /local/v1/* endpoints.')
    }
    return { ok: true, simulated: true, path } as unknown as T
  }
}

export class HttpLocalOperatorBridge implements LocalOperatorBridge {
  readonly mode = 'http' as const
  hasSessionToken(): boolean {
    return Boolean(useAegisStore.getState().operatorToken)
  }
  async request<T>(path: string, init?: RequestInit): Promise<T> {
    const token = useAegisStore.getState().operatorToken
    if (!token) {
      throw new Error('Authorized X-Operator-Token required for /local/v1/* endpoints.')
    }
    return apiFetch<T>(path, {
      ...init,
      headers: {
        ...(init?.headers ?? {}),
        'X-Operator-Token': token,
      },
    })
  }
}

export function getLocalOperatorBridge(dataMode: 'mock' | 'http' = 'mock'): LocalOperatorBridge {
  return dataMode === 'http' ? new HttpLocalOperatorBridge() : new MockLocalOperatorBridge()
}

/**
 * Authorized local operator fetch for /local/v1/* endpoints.
 * Requires X-Operator-Token supplied at runtime by an authorized operator;
 * never embedded in public frontend assets, localStorage, or VITE_* env vars.
 */
export async function localOperatorFetch<T>(path: string, init?: RequestInit): Promise<T> {
  return new HttpLocalOperatorBridge().request<T>(path, init)
}

const DEFAULT_EXAM_ID = 'EX-DEMO2026'

function livePendingError<T>(path: string, detail = 'Endpoint pending M1/M3 integration in live mode'): Promise<T> {
  return Promise.reject(
    new ApiHttpError({
      status: 501,
      code: 'not_implemented',
      detail,
      path,
    })
  )
}

export const httpServices: ServiceRegistry = {
  auth: {
    resolveAccount: () => livePendingError('/api/v1/auth/resolve', 'Pending M1 institutional auth API'),
    validateCredential: () => livePendingError('/api/v1/auth/login', 'Pending M1 institutional auth API'),
    completeLogin: () => livePendingError('/api/v1/auth/login', 'Pending M1 institutional auth API'),
    reauthenticate: () => livePendingError('/api/v1/auth/reauthenticate', 'Pending M1 reauth endpoint'),
    logout: async () => {
      // Clears client reference cleanly; central token revocation pending M1 auth API
    },
  },
  otp: {
    issueOtp: () => livePendingError('/api/v1/auth/otp/challenge', 'Pending M1 OTP endpoint'),
    verifyOtp: () => livePendingError('/api/v1/auth/otp/verify', 'Pending M1 OTP endpoint'),
  },
  biometric: {
    verifySimulatedAadhaar: () => livePendingError('/api/v1/auth/secondary', 'No live Aadhaar verification in this phase'),
  },
  generation: {
    getQuestions: () => livePendingError('/api/v1/exams/{exam}/setter/portfolio', 'Pending M1 Question Setter endpoint'),
    createQuestion: () => livePendingError('/api/v1/exams/{exam}/setter/questions', 'Pending M1 Question Setter endpoint'),
    submitQuestionForReview: () => livePendingError('/api/v1/exams/{exam}/setter/questions/{id}:submit', 'Pending M1 Question Setter endpoint'),
    getPapers: () => livePendingError('/api/v1/exams/{exam}/analytics/papers', 'Use httpExamLifecycle.getPaperAnalytics for aggregate paper summaries'),
    async runGeneration(session, simulateFailure = false) {
      if (simulateFailure) {
        return livePendingError('/api/v1/exams/{exam}/papers:generate', 'Simulated failure excluded in live mode')
      }
      await httpExamLifecycle.generatePapers(DEFAULT_EXAM_ID, { seed: 2026 }, session.sessionId)
      const report = await httpServices.fairness.getFairnessReport(session)
      return { papers: [], fairness: report }
    },
  },
  exam: {
    getStudentSession: () => livePendingError('/local/v1/sessions', 'Use httpExamLifecycle.startCandidateSession on local exam server'),
    completeVerificationAndChecks: () => livePendingError('/local/v1/sessions', 'Handled locally prior to POST /local/v1/sessions'),
    startExam: () => livePendingError('/local/v1/sessions', 'Use httpExamLifecycle.startCandidateSession on local exam server'),
    getExamQuestions: () => livePendingError('/local/v1/sessions/{sid}/paper', 'Use httpExamLifecycle.getCandidatePaper with local exam server session'),
    saveAnswer: () => livePendingError('/local/v1/sessions/{sid}/responses', 'Use httpExamLifecycle.saveCandidateResponse with local exam server session'),
    submitExam: () => livePendingError('/local/v1/sessions/{sid}/submit', 'Use httpExamLifecycle.submitCandidateExam with local exam server session'),
    suspendSession: () => livePendingError('/local/v1/sessions', 'Candidate containment controlled by local server / operator endpoints'),
    authorizeRecovery: () => livePendingError('/local/v1/sessions', 'Resume via POST /local/v1/sessions on local server'),
    resumeAfterRecovery: () => livePendingError('/local/v1/sessions', 'Resume via POST /local/v1/sessions on local server'),
  },
  fairness: {
    async getFairnessReport() {
      const raw = await apiFetch<Record<string, unknown>>(`/api/v1/exams/${DEFAULT_EXAM_ID}/analytics/papers`)
      const fr = (raw.fairness_report ?? {}) as Record<string, unknown>
      const spreads = (raw.rasch_spreads ?? {}) as Record<string, Record<string, { min?: number; max?: number; spread?: number }>>
      const candSpreads = spreads.candidates ?? {}
      const levels: Array<-1.0 | 0.0 | 1.0> = [-1.0, 0.0, 1.0]
      const curves = levels.map((theta) => {
        const key = theta.toFixed(1)
        const entry = candSpreads[key] ?? {}
        const min = Number(entry.min ?? 0)
        const max = Number(entry.max ?? 0)
        const spread = Number(entry.spread ?? Math.max(0, max - min))
        return {
          theta,
          minExpectedScore: min,
          maxExpectedScore: max,
          meanExpectedScore: (min + max) / 2,
          spread,
          paperA: min,
          paperB: (min + max) / 2,
          paperC: max,
        }
      })
      const observedMax = Math.max(0, ...curves.map((c) => c.spread))
      return {
        reportId: String(fr.report_id ?? `FR-${DEFAULT_EXAM_ID}`),
        examId: DEFAULT_EXAM_ID,
        generatedAt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        isDemonstrationData: true,
        maxPermittedSpread: 0.5,
        observedMaxSpread: observedMax,
        passed: Boolean(fr.passed),
        abilityLevels: levels,
        curves,
        outlierPaperIds: [],
        meanPairwiseOverlap: Number(fr.mean_pairwise_overlap ?? 0),
        maxPairwiseOverlap: Number(fr.max_pairwise_overlap ?? 0),
        maxQuestionReuse: Number(fr.max_question_reuse ?? 0),
        maxSetterQuestions: Number(((raw.exposure as Record<string, Record<string, number>> | undefined)?.candidates?.max_in_any_paper) ?? 6),
        constraintViolations: [],
      }
    },
  },
  centres: {
    async listCentres() {
      const raw = await apiFetch<BackendCentre[]>('/api/v1/centres')
      return raw.map((c) => ({
        centreId: c.centre_id,
        name: c.name,
        region: c.region,
        city: c.region,
        connectivity: c.connectivity_at_release,
        examStatus: c.connectivity_at_release === 'offline' ? 'standby' : 'ready',
        registeredTerminals: 40,
        activeSessions: 0,
        incidentCount: 0,
        releaseReady: c.connectivity_at_release === 'online',
        packageId: `PKG-${c.centre_id}`,
        assignedPaperIds: [],
      }))
    },
    getCentreTerminals: () => livePendingError('/local/v1/status', 'Centre terminal telemetry comes from local exam server'),
  },
  trustee: {
    async getReleaseState() {
      const raw = await apiFetch<Array<Record<string, unknown>>>(`/api/v1/exams/${DEFAULT_EXAM_ID}/approvals`)
      const current = useAegisStore.getState().releaseState
      return {
        ...current,
        approvals: current.approvals.map((a) => {
          const match = raw.find((r) => Number(r.trustee_id) === a.trusteeId)
          return match
            ? {
                ...a,
                decision: (String(match.decision ?? 'pending') as 'approve' | 'reject' | 'pending'),
                decidedAt: match.signed_at ? String(match.signed_at) : undefined,
              }
            : a
        }),
      }
    },
    async castDecision(session, decision, comment) {
      const trusteeNum = session.user.assignedTrusteeNumber ?? 1
      const payload = toBackendTrusteeApproval(
        {
          trusteeId: trusteeNum,
          trusteeUserId: session.user.id,
          trusteeName: session.user.displayName,
          organization: 'Trustee',
          decision,
          comment,
          shareCommitmentRef: '',
        },
        DEFAULT_EXAM_ID
      )
      await apiFetch(`/api/v1/exams/${DEFAULT_EXAM_ID}/approvals`, {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      return httpServices.trustee.getReleaseState(session)
    },
  },
  incidents: {
    async listIncidents(_session) {
      const res = await apiFetch<{
        exam_id: string
        incidents: Array<{
          incident_id: string
          kind: string
          summary: string
          created_by: string
          created_at: string
        }>
      }>(`/api/v1/exams/${DEFAULT_EXAM_ID}/incidents`)
      return (res.incidents ?? []).map((i) => ({
        incidentId: i.incident_id,
        timestamp: i.created_at,
        examId: res.exam_id ?? DEFAULT_EXAM_ID,
        centreId: 'CENTRAL',
        centreLocation: 'Central API',
        hallId: 'N/A',
        terminalId: 'N/A',
        sessionId: 'N/A',
        eventType: 'device_integrity_failure',
        detectionMethod: 'auth_guard',
        confidenceStatus: 'manual_review_required',
        availableEvidence: i.summary,
        externalDeviceId: 'Unavailable',
        gpsLocation: 'Unavailable',
        status: 'open',
        custodyHistory: [],
      }))
    },
    reportIncident: () => livePendingError('/api/v1/exams/{exam}/security-events', 'Use httpExamLifecycle.postSecurityEvent with full event envelope'),
    updateIncidentStatus: () => livePendingError('/api/v1/exams/{exam}/incidents/{id}/reviews', 'Use httpExamLifecycle.submitIncidentReview'),
  },
  forensic: {
    async listInvestigations() {
      return []
    },
    markNeedsReview: () => livePendingError('/api/v1/exams/{exam}/incidents/{id}/reviews', 'Use httpExamLifecycle.submitIncidentReview'),
    async submitLeakInvestigation(_session, input) {
      return apiFetch<{
        report: unknown
        adapter_mode?: string
        adapter_signature?: string
        submission_evidence_id?: string
        evidence_bundle_id?: string | null
      }>(`/api/v1/exams/${DEFAULT_EXAM_ID}/leaks`, {
        method: 'POST',
        body: JSON.stringify({
          schema_version: '1.1.0',
          leak_id: `LK-${Date.now().toString().slice(-4)}`,
          exam_id: DEFAULT_EXAM_ID,
          received_at: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
          source_description: input.sourceDocumentName,
          items: input.rawText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean),
        }),
      }).then((raw) => {
        const rep = (raw.report ?? raw) as Record<string, unknown>
        const scoreKind =
          rep.score_kind === 'calibrated_posterior' ? 'calibrated_posterior' : 'heuristic_score'
        return {
          ...(rep as unknown as ReturnType<typeof mockServices.forensic.listInvestigations> extends Promise<Array<infer U>> ? U : never),
          adapterMode: raw.adapter_mode,
          adapterSignature: raw.adapter_signature,
          submissionEvidenceId: raw.submission_evidence_id,
          evidenceBundleId: raw.evidence_bundle_id ?? null,
          assignmentVerification: 'unavailable',
          scoreKind,
        }
      })
    },
  },
  users: {
    listUsers: () => livePendingError('/api/v1/auth/users', 'Pending M1 institutional user directory endpoint'),
    updateUserRole: () => livePendingError('/api/v1/auth/users', 'Pending M1 institutional user role administration'),
    toggleUserStatus: () => livePendingError('/api/v1/auth/users', 'Pending M1 user account governance endpoint'),
  },
  audit: {
    async listAuditEvents() {
      const raw = await apiFetch<BackendAuditEvent[] | { events: BackendAuditEvent[] }>(
        `/api/v1/exams/${DEFAULT_EXAM_ID}/audit`
      )
      const list = Array.isArray(raw) ? raw : (raw.events ?? [])
      return list.map((ev) => ({
        eventId: ev.event_id,
        sequence: ev.sequence,
        timestamp: ev.timestamp,
        examId: ev.exam_id,
        actorId: ev.actor_id,
        actorRole: 'security_ops',
        action: ev.action,
        entityType: 'exam',
        entityId: ev.subject_ids?.[0] ?? ev.exam_id,
        outcome: 'success',
        detail: `${ev.action} by ${ev.actor_id}`,
        illustrativeHash: ev.event_sha256,
        prevEventHash: ev.prev_event_sha256,
        verificationStatus: 'verified_backend',
      }))
    },
  },
  compliance: {
    async listChecks() {
      const raw = await apiFetch<BackendComplianceResult>(
        `/api/v1/exams/${DEFAULT_EXAM_ID}/compliance`
      )
      return raw.checks.map((c) => ({
        checkId: c.requirement_id,
        category: 'Contract',
        owner: 'M1',
        requirement: c.description,
        status: c.status,
        measuredValue: c.measured_value ?? null,
        threshold: c.threshold ?? null,
        evidenceSummary: c.evidence ?? '',
        testRef: c.test_ref ?? null,
        lastEvaluatedAt: raw.generated_at,
      }))
    },
  },
  release: {
    listPackages: () => livePendingError('/api/v1/exams/{exam}/packages/{centre}', 'Requires centre-signed Ed25519 request'),
    setScheduledReleaseTime: () => livePendingError('/api/v1/exams', 'Scheduled release T is immutable once exam is created'),
    async attemptOnlineRelease(_session, centreId = 'C001') {
      const res = await apiFetch<{ token: unknown; raw_bytes: number }>(
        `/api/v1/exams/${DEFAULT_EXAM_ID}/release/${centreId}`,
        { method: 'POST' }
      )
      return {
        ok: true,
        message: `Live release token issued (${res.raw_bytes} B).`,
        releaseState: useAegisStore.getState().releaseState,
      }
    },
    async issueOfflineReleaseToken(_session, centreId) {
      const res = await apiFetch<{ token_b64: string; raw_bytes: number; encoded_bytes: number }>(
        `/api/v1/exams/${DEFAULT_EXAM_ID}/release/${centreId}/offline-token?qr=true`,
        { method: 'POST' }
      )
      return {
        ok: true,
        token: res.token_b64,
        message: `Offline token issued (${res.encoded_bytes} B).`,
      }
    },
  },
  watermark: mockServices.watermark,
}

/**
 * Full M1/M2/M3 backend lifecycle & forensic HTTP endpoints aligned with
 * origin/m1/phase5-m3-integration (v1.1.0 / forensic-1.0.0).
 * Bearer auth tokens and centre Ed25519 headers must be supplied via trusted headers/bridges,
 * never embedded in public frontend assets or localStorage.
 */
export const httpExamLifecycle = {
  getHealth: () => apiFetch<{ status: string; time_service?: string }>('/health'),
  listSchemas: () => apiFetch<{ version: string; schemas: string[] }>('/api/v1/schemas'),
  getTrustAnchors: () => apiFetch<Record<string, unknown>>('/api/v1/trust-anchors'),
  getReadiness: (examId = DEFAULT_EXAM_ID) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/readiness`),
  getDashboard: (examId = DEFAULT_EXAM_ID) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/dashboard`),
  closeExam: (examId: string, bearerToken: string) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/close`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  verifyAssignments: (examId: string, bearerToken: string) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/assignments:verify`, {
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  registerCentre: (body: Record<string, unknown>, bearerToken: string) =>
    apiFetch<Record<string, unknown>>('/api/v1/centres', {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
    }),
  syncCentreAudit: (examId: string, body: { events: unknown[] }) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/audit/sync`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  startCandidateSession: (body: { candidate_id: string; pin: string }) =>
    apiFetch<{ session_id: string; resumed: boolean }>('/local/v1/sessions', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getCandidatePaper: (sessionId: string) =>
    apiFetch<{
      candidate_id: string
      marks_per_question: number
      questions: Array<{
        question_id: string
        topic_id: string
        stem: string
        answered: boolean
        options: Array<{ display_label: string; text: string }>
      }>
    }>(`/local/v1/sessions/${sessionId}/paper`),
  saveCandidateResponse: (
    sessionId: string,
    body: { question_id: string; display_label: string | null }
  ) =>
    apiFetch<{ saved: boolean }>(`/local/v1/sessions/${sessionId}/responses`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  submitCandidateExam: (sessionId: string) =>
    apiFetch<{ submitted: boolean }>(`/local/v1/sessions/${sessionId}/submit`, {
      method: 'POST',
    }),
  createExam: (body: { exam_id: string; release_at: string }, bearerToken: string) =>
    apiFetch(`/api/v1/exams`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
    }),
  ingestPapers: (
    examId: string,
    body: { bank: unknown[]; papers: unknown[]; fairness_report: unknown; candidate_groups?: unknown[] },
    bearerToken: string
  ) =>
    apiFetch(`/api/v1/exams/${examId}/papers:ingest`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
    }),
  seedSynthetic: (examId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/papers:synthetic`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  generatePapers: (
    examId: string,
    body: { seed: number; question_count?: number; paper_count?: number; centre_count?: number },
    bearerToken: string,
    signal?: AbortSignal
  ) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/papers:generate`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
      signal,
    }),
  getPaperAnalytics: (examId = DEFAULT_EXAM_ID, bearerToken?: string) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/analytics/papers`, {
      headers: bearerToken ? { Authorization: `Bearer ${bearerToken}` } : undefined,
    }),
  createIncident: (
    examId: string,
    body: { dedup_key: string; summary: string },
    bearerToken: string
  ) =>
    apiFetch<{ incident_id: string; exam_id: string; created: boolean }>(
      `/api/v1/exams/${examId}/incidents`,
      {
        method: 'POST',
        headers: { Authorization: `Bearer ${bearerToken}` },
        body: JSON.stringify(body),
      }
    ),
  listIncidents: (examId: string, bearerToken?: string) =>
    apiFetch<{
      exam_id: string
      incidents: Array<{
        incident_id: string
        kind: string
        summary: string
        created_by: string
        created_at: string
      }>
    }>(`/api/v1/exams/${examId}/incidents`, {
      headers: bearerToken ? { Authorization: `Bearer ${bearerToken}` } : undefined,
    }),
  getIncident: (examId: string, incidentId: string, bearerToken: string) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/incidents/${incidentId}`, {
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  correlateIncident: (
    examId: string,
    incidentId: string,
    body: { evidence_id: string },
    bearerToken: string,
    forensicGrant?: string
  ) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/incidents/${incidentId}/correlate`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${bearerToken}`,
        ...(forensicGrant ? { 'X-Forensic-Grant': forensicGrant } : {}),
      },
      body: JSON.stringify(body),
    }),
  postSecurityEvent: (
    examId: string,
    body: {
      event_id: string
      category: string
      source_event_id: string
      observed_at: string
      incident_id?: string
      actor_ref?: string
      centre_id?: string
      paper_id?: string
      session_id?: string
      device_ref?: string
      payload?: Record<string, unknown>
    },
    bearerToken: string
  ) =>
    apiFetch<{
      status: string
      incident_id: string
      event_id: string
      provenance: string
      persisted: boolean
      executed: false
    }>(`/api/v1/exams/${examId}/security-events`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
    }),
  getIncidentTimeline: (examId: string, incidentId: string, bearerToken: string) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/incidents/${incidentId}/timeline`, {
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  getIncidentAssessments: (examId: string, incidentId: string, bearerToken: string) =>
    apiFetch<Record<string, unknown>>(
      `/api/v1/exams/${examId}/incidents/${incidentId}/assessments`,
      { headers: { Authorization: `Bearer ${bearerToken}` } }
    ),
  getIncidentHypotheses: (examId: string, incidentId: string, bearerToken: string) =>
    apiFetch<Record<string, unknown>>(
      `/api/v1/exams/${examId}/incidents/${incidentId}/hypotheses`,
      { headers: { Authorization: `Bearer ${bearerToken}` } }
    ),
  getIncidentRecommendations: (examId: string, incidentId: string, bearerToken: string) =>
    apiFetch<Record<string, unknown>>(
      `/api/v1/exams/${examId}/incidents/${incidentId}/recommendations`,
      { headers: { Authorization: `Bearer ${bearerToken}` } }
    ),
  submitIncidentReview: (
    examId: string,
    incidentId: string,
    body: {
      decision: 'accepted' | 'rejected' | 'needs_more_evidence'
      idempotency_key: string
      comment?: string
    },
    bearerToken: string
  ) =>
    apiFetch<{
      incident_id: string
      sequence: number
      created: boolean
      executed: false
    }>(`/api/v1/exams/${examId}/incidents/${incidentId}/reviews`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
    }),
  allocateGroups: (examId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/allocation`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  finalizeSelection: (examId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/selection:finalize`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  freezeAssignments: (examId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/assignments:freeze`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  getCommitment: (examId = DEFAULT_EXAM_ID) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/assignments/commitment`),
  verifyAssignmentProof: (examId: string, proof: Record<string, unknown>) =>
    apiFetch(`/api/v1/exams/${examId}/assignments:verify-proof`, {
      method: 'POST',
      body: JSON.stringify(proof),
    }),
  distributePackages: (examId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/distribute`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  getApprovalStatement: (examId = DEFAULT_EXAM_ID) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/approvals/statement`),
  getChainStatus: (examId = DEFAULT_EXAM_ID) =>
    apiFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/chain`),
  anchorChain: (examId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/chain:anchor`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  checkpointAudit: (examId: string, body: Record<string, unknown>, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/audit:checkpoint`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
    }),
  getForensicScope: (
    examId: string,
    scope: 'papers' | 'bank' | 'assignments' | 'release-evidence' | 'audit-snapshot' | 'checkpoints',
    bearerToken: string,
    forensicGrant?: string
  ) =>
    apiFetch(`/api/v1/exams/${examId}/forensics/${scope}`, {
      headers: {
        Authorization: `Bearer ${bearerToken}`,
        ...(forensicGrant ? { 'X-Forensic-Grant': forensicGrant } : {}),
      },
    }),
  issueForensicGrant: (
    examId: string,
    body: { incident_id: string; reason: string; minutes: number },
    bearerToken: string
  ) =>
    apiFetch(`/api/v1/exams/${examId}/forensics/early-access`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
      body: JSON.stringify(body),
    }),
  listEvidence: (examId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/evidence`, {
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  verifyEvidence: (examId: string, evidenceId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/evidence/${evidenceId}:verify`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  getEvidenceCustody: (examId: string, evidenceId: string, bearerToken: string) =>
    apiFetch(`/api/v1/exams/${examId}/evidence/${evidenceId}/custody`, {
      headers: { Authorization: `Bearer ${bearerToken}` },
    }),
  retrieveEvidenceContent: (
    examId: string,
    evidenceId: string,
    purpose: string,
    bearerToken: string
  ) => {
    if (!purpose.trim()) {
      return Promise.reject(new Error('Retrieval purpose query parameter is required.'))
    }
    return apiFetch(
      `/api/v1/exams/${examId}/evidence/${evidenceId}/content?purpose=${encodeURIComponent(purpose.trim())}`,
      { headers: { Authorization: `Bearer ${bearerToken}` } }
    )
  },
}
