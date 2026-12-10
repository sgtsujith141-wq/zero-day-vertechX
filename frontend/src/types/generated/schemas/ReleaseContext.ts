/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/ReleaseContext.v1.json */

export type CentreId = string
export type ExamId = string
export type PackageId = string
export type PaperId = string
export type ReleaseAt = string
export type SchemaVersion = '1.2.0'

/**
 * Binding context. Used as AES-GCM associated data and HKDF info.
 */
export interface ReleaseContext {
  centre_id: CentreId
  exam_id: ExamId
  package_id: PackageId
  paper_id: PaperId
  release_at: ReleaseAt
  schema_version?: SchemaVersion
}
