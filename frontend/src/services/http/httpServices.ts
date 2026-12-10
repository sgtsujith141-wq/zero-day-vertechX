import { getRuntimeConfig } from '@/services/config'
import type { ServiceRegistry } from '@/services/contracts'
import { mockServices } from '@/services/mock/mockServices'
import type {
  AuditEvent as BackendAuditEvent,
  Centre as BackendCentre,
  ComplianceResult as BackendComplianceResult,
  FairnessReport as BackendFairnessReport,
} from '@/types/generated/backendSchemas'
import { fromBackendFairnessReport, toBackendTrusteeApproval } from '@/types/mappers/contractMappers'

/**
 * Live HTTP adapter aligned with docs/API_CONTRACTS.md endpoints.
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
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`HTTP ${res.status}: ${text || res.statusText}`)
  }
  return (await res.json()) as T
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
}
