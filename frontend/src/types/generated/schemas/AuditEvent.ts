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
  | 'exam_created'
  | 'centre_registered'
  | 'papers_allocated'
  | 'selection_confirmed'
  | 'selection_fallback'
  | 'state_changed'
  | 'time_epoch_registered'
  | 'centre_authenticated'
  | 'auth_rejected'
  | 'invalid_token'
  | 'integrity_failure'
  | 'candidate_session'
  | 'candidate_response'
  | 'connectivity_changed'
  | 'audit_synced'
  | 'chain_anchored'
  | 'checkpoint_created'
  | 'forensic_evidence'
export type ActorId = string
export type ActorType = 'central' | 'trustee' | 'centre' | 'time_service' | 'investigator' | 'system'
export type CentreId = string | null
export type EventId = string
export type EventSha256 = string
export type ExamId = string
export type PayloadSha256 = string
export type PrevEventSha256 = string
export type ReceivedAt = string | null
export type SchemaVersion = '1.2.0'
export type Sequence = number
export type SignatureB64 = string | null
export type SignerKeyId = string | null
export type SubjectIds = string[]
export type Timestamp = string

/**
 * PUBLIC signed, hash-chained audit record (one chain per actor_id).
 *
 * event_sha256 = SHA-256(domain || canonical body), where body is every field
 * except event_sha256, signature_b64 and received_at. signature_b64 is the
 * actor's Ed25519 signature over event_sha256. `timestamp` is the actor's
 * local clock; `received_at` is assigned by the central authority on receipt
 * and is NOT covered by the actor's signature.
 */
export interface AuditEvent {
  action: AuditAction
  actor_id: ActorId
  actor_type: ActorType
  centre_id?: CentreId
  details?: Details
  event_id: EventId
  event_sha256: EventSha256
  exam_id: ExamId
  payload_sha256: PayloadSha256
  prev_event_sha256: PrevEventSha256
  received_at?: ReceivedAt
  schema_version?: SchemaVersion
  sequence: Sequence
  signature_b64?: SignatureB64
  signer_key_id?: SignerKeyId
  subject_ids?: SubjectIds
  timestamp: Timestamp
}
/**
 * Non-sensitive summary; never keys, shares, tokens or paper content
 */
export interface Details {
  [k: string]: string | number | boolean | null
}
