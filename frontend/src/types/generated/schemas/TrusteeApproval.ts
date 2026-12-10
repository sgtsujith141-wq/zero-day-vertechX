/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/TrusteeApproval.v1.json */

export type ApprovalId = string
export type ApprovalDecision = 'approve' | 'reject'
export type ExamId = string
export type SchemaVersion = '1.2.0'
export type ScopeCentreIds = string[] | 'ALL'
export type SignatureB64 = string
export type SignedAt = string
/**
 * SHA-256 of the canonical statement being signed
 */
export type StatementSha256 = string
export type TrusteeId = number
export type TrusteeKeyId = string

/**
 * PUBLIC signed approval statement from one of the five trustees.
 */
export interface TrusteeApproval {
  approval_id: ApprovalId
  decision: ApprovalDecision
  exam_id: ExamId
  schema_version?: SchemaVersion
  scope_centre_ids?: ScopeCentreIds
  signature_b64: SignatureB64
  signed_at: SignedAt
  statement_sha256: StatementSha256
  trustee_id: TrusteeId
  trustee_key_id: TrusteeKeyId
}
