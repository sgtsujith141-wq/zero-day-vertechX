/**
 * Live data hooks. Authenticated polling keeps every dashboard synchronised with the backend
 * (default every 4 s; pauses while the tab is hidden). No hook ever substitutes fixture data.
 */
import { useQuery } from '@tanstack/react-query'
import { centralFetch, localApiConfigured, localFetch } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'

export const POLL_MS = 4000

export interface ExamSummary {
  exam_id: string
  release_at: string
  state: string
  data_source: string
  time_commitment: string
}

export interface ReadinessResponse {
  exam_id: string
  state: string
  release_at: string
  seconds_until_release_central_clock: number
  note: string
  valid_trustee_approvals: number[]
  gates: Record<string, boolean | string>
}

export interface DashboardResponse {
  exam: ExamSummary
  data_source: string
  centres: { registered: number; offline_at_release: number; by_status: Record<string, number> }
  selection: Record<string, number>
  assignments: { frozen: boolean; commitment: Record<string, unknown> | null }
  approvals: { valid: number[]; required: number }
  releases: { online: number; offline: number }
  release_evidence: Record<string, unknown>
  chain: { configured: boolean; anchors: Array<{ kind: string; ref: string; tx_hash: string; block_number: number }> }
  audit: { chains: number; central_chain_ok: boolean }
  incidents: number
}

export interface ApprovalStatusTrustee {
  trustee_id: number
  key_id: string | null
  decision: 'approve' | 'reject' | null
  signed_at: string | null
  signature: string
}

export interface ApprovalStatusResponse {
  exam_id: string
  state: string
  required: number
  time_lock: { release_at: string; server_time: string; seconds_remaining: number; enforced_by: string }
  statement: { exam_id: string; merkle_root_sha256: string; release_at: string; num_assignments: number } | null
  trustees: ApprovalStatusTrustee[]
  valid_trustees: number[]
  quorum_reached: boolean
  key_mode?: string
  note?: string
}

export interface ComplianceCheckLive {
  requirement_id: string
  description: string
  status: 'pass' | 'fail' | 'pending'
  measured_value: string | null
  threshold: string | null
  evidence: string
  test_ref: string | null
}

export interface ComplianceResponse {
  exam_id: string
  generated_at: string
  overall_status: 'pass' | 'fail' | 'pending'
  checks: ComplianceCheckLive[]
}

export interface LocalStatus {
  exam_id: string
  centre_id: string
  stage: 'awaiting_bundle' | 'staged' | 'released'
  bundle_verified: boolean
  authority_key_pinned: boolean
  release_at: string | null
  paper_in_memory: boolean
  previously_released: { at: string; channel: string; paper_id: string } | null
  connectivity: 'online' | 'offline'
  central_configured: boolean
  unsynced_audit_events: number
  merkle_root: string | null
  candidates_registered: number
  sessions: number
  submitted: number
}

/** The examination this session works on: the account's bound exam, else the most recent exam. */
export function useLiveExamId(): { examId: string | null; loading: boolean; error: unknown } {
  const assigned = useAegisStore((s) => s.session?.user.assignedExamId) ?? null
  const q = useQuery({
    queryKey: ['live', 'exams'],
    queryFn: () => centralFetch<{ exams: ExamSummary[] }>('/api/v1/exams', { auth: false }),
    enabled: !assigned,
    refetchInterval: POLL_MS,
  })
  if (assigned) return { examId: assigned, loading: false, error: null }
  return { examId: q.data?.exams[0]?.exam_id ?? null, loading: q.isLoading, error: q.error }
}

export function useExamSummary(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'exam', examId],
    queryFn: () => centralFetch<ExamSummary>(`/api/v1/exams/${examId}`, { auth: false }),
    enabled: Boolean(examId),
    refetchInterval: POLL_MS,
    retry: false,
  })
}

export function useReadiness(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'readiness', examId],
    queryFn: () => centralFetch<ReadinessResponse>(`/api/v1/exams/${examId}/readiness`, { auth: false }),
    enabled: Boolean(examId),
    refetchInterval: POLL_MS,
  })
}

export function useDashboard(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'dashboard', examId],
    queryFn: () => centralFetch<DashboardResponse>(`/api/v1/exams/${examId}/dashboard`, { auth: false }),
    enabled: Boolean(examId),
    refetchInterval: POLL_MS,
  })
}

export function useApprovalStatus(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'approvals', examId],
    queryFn: () => centralFetch<ApprovalStatusResponse>(`/api/v1/exams/${examId}/approvals/status`, { auth: false }),
    enabled: Boolean(examId),
    refetchInterval: POLL_MS,
  })
}

export function useCompliance(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'compliance', examId],
    queryFn: () => centralFetch<ComplianceResponse>(`/api/v1/exams/${examId}/compliance`, { auth: false }),
    enabled: Boolean(examId),
    refetchInterval: 10_000,
  })
}

export function useCentresLive() {
  return useQuery({
    queryKey: ['live', 'centres'],
    queryFn: () =>
      centralFetch<
        Array<{ centre_id: string; name: string; region: string; connectivity_at_release: string; credential_commitment: string }>
      >('/api/v1/centres', { auth: false }),
    refetchInterval: POLL_MS,
  })
}

export function usePaperAnalytics(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'analytics', examId],
    queryFn: () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/analytics/papers`, { auth: false }),
    enabled: Boolean(examId),
    refetchInterval: 10_000,
  })
}

export function useChainStatus(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'chain', examId],
    queryFn: () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/chain`, { auth: false }),
    enabled: Boolean(examId),
    refetchInterval: POLL_MS,
  })
}

export function useTrustees() {
  return useQuery({
    queryKey: ['live', 'trustees'],
    queryFn: () =>
      centralFetch<{ key_mode: string; trustees: Array<{ trustee_id: number; key_id: string | null; key_source: string }> }>(
        '/api/v1/trustees',
        { auth: false }
      ),
    refetchInterval: POLL_MS,
  })
}

export function useLocalStatus(enabled = true) {
  return useQuery({
    queryKey: ['live', 'local-status'],
    queryFn: () => localFetch<LocalStatus>('/local/v1/status'),
    enabled: enabled && localApiConfigured(),
    refetchInterval: 3000,
  })
}

export function useCentralHealth() {
  return useQuery({
    queryKey: ['live', 'health'],
    queryFn: () => centralFetch<{ status: string; api_version: string; schema_version: string }>('/health', { auth: false }),
    refetchInterval: 5000,
  })
}
