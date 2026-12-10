/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/AuditEvent.v1.json */

export type AuditAction =
  | 'question_bank_loaded'
  | 'papers_generated'
  | 'fairness_verified'
  | 'selection_committed'
  | 'assignments_frozen'
  | 'package_encrypted'
  | 'package_distributed'
  | 'trustee_approved'
  | 'trustee_rejected'
  | 'time_factor_published'
  | 'release_online'
  | 'release_offline_token_issued'
  | 'package_decrypted'
  | 'decrypt_rejected'
  | 'leak_investigated'
  | 'compliance_run'
export type ActorId = string
export type ActorType = 'central' | 'trustee' | 'centre' | 'time_service' | 'investigator' | 'system'
export type EventId = string
export type EventSha256 = string
export type ExamId = string
export type PayloadSha256 = string
export type PrevEventSha256 = string
export type SchemaVersion = '1.0.0'
export type Sequence = number
export type SignatureB64 = string | null
export type SubjectIds = string[]
export type Timestamp = string

/**
 * PUBLIC hash-chained audit record. event_sha256 = H(prev || canonical body).
 */
export interface AuditEvent {
  action: AuditAction
  actor_id: ActorId
  actor_type: ActorType
  event_id: EventId
  event_sha256: EventSha256
  exam_id: ExamId
  payload_sha256: PayloadSha256
  prev_event_sha256: PrevEventSha256
  schema_version?: SchemaVersion
  sequence: Sequence
  signature_b64?: SignatureB64
  subject_ids?: SubjectIds
  timestamp: Timestamp
}
