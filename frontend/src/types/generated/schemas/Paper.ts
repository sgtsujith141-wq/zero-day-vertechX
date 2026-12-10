/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/Paper.v1.json */

export type ExamId = string
export type GenerationSeed = number
export type GeneratorVersion = string
export type PaperId = string
/**
 * SHA-256 of canonical ordered question_ids
 */
export type PaperSha256 = string
/**
 * @minItems 90
 * @maxItems 90
 */
export type QuestionIds = string[]
export type SchemaVersion = '1.0.0'
export type PaperStatus = 'candidate' | 'selected' | 'discarded'

/**
 * CENTRAL-ONLY paper definition (question ids + composition claims).
 *
 * topic_counts / setter_counts are claims made by the generator; the
 * FairnessVerifier must recompute them from the bank.
 */
export interface Paper {
  exam_id: ExamId
  generation_seed: GenerationSeed
  generator_version: GeneratorVersion
  paper_id: PaperId
  paper_sha256: PaperSha256
  question_ids: QuestionIds
  schema_version?: SchemaVersion
  setter_counts: SetterCounts
  status?: PaperStatus
  topic_counts: TopicCounts
}
export interface SetterCounts {
  /**
   * This interface was referenced by `SetterCounts`'s JSON-Schema definition
   * via the `patternProperty` "^S(0[1-9]|[1-3][0-9]|40)$".
   */
  [k: string]: number
}
export interface TopicCounts {
  /**
   * This interface was referenced by `TopicCounts`'s JSON-Schema definition
   * via the `patternProperty` "^T(0[1-9]|10)$".
   */
  [k: string]: number
}
