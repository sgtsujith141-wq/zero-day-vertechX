/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/ComplianceResult.v1.json */

export type Description = string
export type Evidence = string
export type MeasuredValue = string | null
export type RequirementId = string
export type SchemaVersion = '1.0.0'
export type CheckStatus = 'pass' | 'fail' | 'pending' | 'not_applicable'
export type TestRef = string | null
export type Threshold = string | null
/**
 * @minItems 1
 */
export type Checks = ComplianceCheck[]
export type ExamId = string
export type GeneratedAt = string
export type RunId = string
export type SchemaVersion1 = '1.0.0'

export interface ComplianceResult {
  checks: Checks
  exam_id: ExamId
  generated_at: GeneratedAt
  overall_status: CheckStatus
  run_id: RunId
  schema_version?: SchemaVersion1
}
export interface ComplianceCheck {
  description: Description
  evidence?: Evidence
  measured_value?: MeasuredValue
  requirement_id: RequirementId
  schema_version?: SchemaVersion
  status: CheckStatus
  test_ref?: TestRef
  threshold?: Threshold
}
