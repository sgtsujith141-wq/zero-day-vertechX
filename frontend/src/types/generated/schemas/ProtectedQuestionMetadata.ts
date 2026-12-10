/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/ProtectedQuestionMetadata.v1.json */

/**
 * SHA-256 of canonical QuestionContent JSON
 */
export type ContentSha256 = string
export type OptionLabel = 'A' | 'B' | 'C' | 'D'
/**
 * Rasch item difficulty b (logits)
 */
export type Difficulty = number
export type QuestionId = string
export type SchemaVersion = '1.2.0'
export type SetterId = string

/**
 * CENTRAL-ONLY. Never included in a DistributedPaper or EncryptedPackage.
 */
export interface ProtectedQuestionMetadata {
  content_sha256: ContentSha256
  correct_option: OptionLabel
  difficulty: Difficulty
  question_id: QuestionId
  schema_version?: SchemaVersion
  setter_id: SetterId
}
