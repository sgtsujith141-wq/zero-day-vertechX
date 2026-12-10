/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/DistributedPaper.v1.json */

export type ExamId = string
export type MarksPerQuestion = 1
export type PaperId = string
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
 * @minItems 90
 * @maxItems 90
 */
export type Questions = QuestionContent[]
export type SchemaVersion2 = '1.2.0'

/**
 * DISTRIBUTABLE plaintext that is encrypted into an EncryptedPackage.
 *
 * Contains no answer key, difficulty or setter identity.
 */
export interface DistributedPaper {
  exam_id: ExamId
  marks_per_question?: MarksPerQuestion
  paper_id: PaperId
  questions: Questions
  schema_version?: SchemaVersion2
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
