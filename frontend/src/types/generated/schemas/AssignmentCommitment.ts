/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/AssignmentCommitment.v1.json */

/**
 * Local blockchain anchor, if anchored
 */
export type ChainTxHash = string | null
export type ExamId = string
export type FrozenAt = string
export type MerkleRootSha256 = string
export type NumAssignments = number
export type SchemaVersion = '1.2.0'
/**
 * Ed25519 signature by the central authority
 */
export type SignatureB64 = string
export type SignerKeyId = string

/**
 * PUBLIC signed Merkle root over all frozen CentreAssignment leaves.
 */
export interface AssignmentCommitment {
  chain_tx_hash?: ChainTxHash
  exam_id: ExamId
  frozen_at: FrozenAt
  merkle_root_sha256: MerkleRootSha256
  num_assignments: NumAssignments
  schema_version?: SchemaVersion
  signature_b64: SignatureB64
  signer_key_id: SignerKeyId
}
