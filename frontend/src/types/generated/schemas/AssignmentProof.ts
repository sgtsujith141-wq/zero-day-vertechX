/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/AssignmentProof.v1.json */

export type AssignmentVersion = number
export type CentreId = string
export type ExamId = string
/**
 * SHA-256 of the canonical signed EncryptedPackage
 */
export type PackageSha256 = string
/**
 * Selected paper commitment (Paper.paper_sha256)
 */
export type PaperSha256 = string
export type ReleaseAt = string
export type SchemaVersion = '1.2.0'
export type LeafSha256 = string
export type MerkleRootSha256 = string
export type Proof = string[]
export type SchemaVersion1 = '1.2.0'

/**
 * PUBLIC Merkle inclusion proof. Each step is 'L:<hex>' or 'R:<hex>' (sibling side).
 */
export interface AssignmentProof {
  leaf: AssignmentLeaf
  leaf_sha256: LeafSha256
  merkle_root_sha256: MerkleRootSha256
  proof: Proof
  schema_version?: SchemaVersion1
}
/**
 * PUBLIC Merkle leaf for one frozen assignment (no candidate ids, no content).
 */
export interface AssignmentLeaf {
  assignment_version?: AssignmentVersion
  centre_id: CentreId
  exam_id: ExamId
  package_sha256: PackageSha256
  paper_sha256: PaperSha256
  release_at: ReleaseAt
  schema_version?: SchemaVersion
}
