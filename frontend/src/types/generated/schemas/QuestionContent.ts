/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/QuestionContent.v1.json */

export type OptionLabel = 'A' | 'B' | 'C' | 'D'
export type SchemaVersion = '1.0.0'
export type Text = string
/**
 * @minItems 4
 * @maxItems 4
 */
export type Options = QuestionOption[]
export type QuestionId = string
export type SchemaVersion1 = '1.0.0'
export type Stem = string
export type TopicId = string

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
