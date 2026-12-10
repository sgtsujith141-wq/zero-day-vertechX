/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/LeakSubmission.v1.json */

export type ExamId = string
/**
 * @minItems 20
 * @maxItems 90
 */
export type Items = string[]
export type LeakId = string
export type ReceivedAt = string
export type SchemaVersion = '1.0.0'
export type SourceDescription = string

/**
 * Input to forensic investigation: 20..90 leaked item texts.
 */
export interface LeakSubmission {
  exam_id: ExamId
  items: Items
  leak_id: LeakId
  received_at: ReceivedAt
  schema_version?: SchemaVersion
  source_description?: SourceDescription
}
