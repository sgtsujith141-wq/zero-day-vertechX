/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/CentreAssignment.v1.json */

export type AssignmentId = string
/**
 * @minItems 3
 * @maxItems 3
 */
export type CandidatePaperIds = string[]
export type CentreId = string
export type ExamId = string
export type Frozen = boolean
export type FrozenAt = string | null
export type MerkleLeafSha256 = string | null
export type SchemaVersion = '1.0.0'
export type SelectedPaperId = string
/**
 * Commitment published before selection is revealed
 */
export type SelectionCommitment = string

/**
 * CENTRAL-ONLY until frozen; the frozen leaf hash is PUBLIC.
 *
 * candidate_paper_ids must never be revealed to centre authorities.
 */
export interface CentreAssignment {
  assignment_id: AssignmentId
  candidate_paper_ids: CandidatePaperIds
  centre_id: CentreId
  exam_id: ExamId
  frozen: Frozen
  frozen_at?: FrozenAt
  merkle_leaf_sha256?: MerkleLeafSha256
  schema_version?: SchemaVersion
  selected_paper_id: SelectedPaperId
  selection_commitment: SelectionCommitment
}
