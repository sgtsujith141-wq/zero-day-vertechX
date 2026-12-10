/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/Question.v1.json */

export type OptionLabel = 'A' | 'B' | 'C' | 'D'
export type SchemaVersion = '1.2.0'
export type Text = string
/**
 * @minItems 4
 * @maxItems 4
 */
export type Options = QuestionOption[]
export type QuestionId = string
export type SchemaVersion1 = '1.2.0'
export type Stem = string
export type TopicId = string
/**
 * SHA-256 of canonical QuestionContent JSON
 */
export type ContentSha256 = string
/**
 * Rasch item difficulty b (logits)
 */
export type Difficulty = number
export type QuestionId1 = string
export type SchemaVersion2 = '1.2.0'
export type SetterId = string
export type SchemaVersion3 = '1.2.0'

/**
 * CENTRAL-ONLY bank record = public content + protected metadata.
 */
export interface Question {
  content: QuestionContent
  protected: ProtectedQuestionMetadata
  schema_version?: SchemaVersion3
}
/**
 * DISTRIBUTABLE. What a candidate sees. No answer, no difficulty, no setter.
 */
export interface QuestionContent {
  options: Options
  question_id: QuestionId
  schema_version?: SchemaVersion1
  stem: Stem
  topic_id: TopicId
}
export interface QuestionOption {
  label: OptionLabel
  schema_version?: SchemaVersion
  text: Text
}
/**
 * CENTRAL-ONLY. Never included in a DistributedPaper or EncryptedPackage.
 */
export interface ProtectedQuestionMetadata {
  content_sha256: ContentSha256
  correct_option: OptionLabel
  difficulty: Difficulty
  question_id: QuestionId1
  schema_version?: SchemaVersion2
  setter_id: SetterId
}
