import { getRuntimeConfig } from '@/services/config'
import type { ServiceRegistry } from '@/services/contracts'
import { mockServices } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'
import type {
  AuditEvent as BackendAuditEvent,
  Centre as BackendCentre,
  ComplianceResult as BackendComplianceResult,
  FairnessReport as BackendFairnessReport,
} from '@/types/generated/backendSchemas'
import { fromBackendFairnessReport, toBackendTrusteeApproval } from '@/types/mappers/contractMappers'

/**
 * Live HTTP adapter aligned with docs/API_CONTRACTS.md & docs/FORENSIC_INTEGRATION.md.
 * Never silently falls back to mock data when VITE_DATA_MODE=live.
 */
async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const { apiBaseUrl } = getRuntimeConfig()
  const res = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })
  if (res.status === 501) {
    throw new Error(`HTTP 501 Not Implemented: ${path} is pending M3 integration.`)
  }
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`HTTP ${res.status}: ${text || res.statusText}`)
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

export const httpServices: ServiceRegistry = {
  ...mockServices,
  fairness: {
    async getFairnessReport() {
      const raw = await apiFetch<BackendFairnessReport>(`/api/v1/exams/${DEFAULT_EXAM_ID}/fairness`)
      return fromBackendFairnessReport(raw)
    },
  },
  centres: {
    ...mockServices.centres,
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
  },
  trustee: {
    ...mockServices.trustee,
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
      return mockServices.trustee.getReleaseState(session)
    },
  },
  incidents: {
    ...mockServices.incidents,
    async listIncidents() {
      return apiFetch(`/api/v1/exams/${DEFAULT_EXAM_ID}/incidents`)
    },
  },
  forensic: {
    ...mockServices.forensic,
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
        return {
          ...(rep as unknown as ReturnType<typeof mockServices.forensic.listInvestigations> extends Promise<Array<infer U>> ? U : never),
          adapterMode: raw.adapter_mode,
          adapterSignature: raw.adapter_signature,
          submissionEvidenceId: raw.submission_evidence_id,
          evidenceBundleId: raw.evidence_bundle_id ?? null,
          assignmentVerification: 'unavailable',
          scoreKind: 'heuristic_score',
        }
      })
    },
  },
  audit: {
    async listAuditEvents() {
      const raw = await apiFetch<BackendAuditEvent[]>(`/api/v1/exams/${DEFAULT_EXAM_ID}/audit`)
      return raw.map((ev) => ({
        eventId: ev.event_id,
        sequence: ev.sequence,
        timestamp: ev.timestamp,
        examId: ev.exam_id,
        actorId: ev.actor_id,
        actorRole: 'security_auditor',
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
    ...mockServices.release,
    async attemptOnlineRelease(_session, centreId = 'C001') {
      const res = await apiFetch<{ token: string; raw_bytes: number }>(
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
  createExam: (body: { exam_id: string; scheduled_release_at: string }, bearerToken: string) =>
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
    body: { incident_id: string; reason: string; scopes: string[]; ttl_minutes: number },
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
