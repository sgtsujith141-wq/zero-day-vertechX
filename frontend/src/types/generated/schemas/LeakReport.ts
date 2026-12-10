/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/LeakReport.v1.json */

export type EstimatedDecoyFraction = number
export type EvidenceSha256 = string
export type ExamId = string
export type GeneratedAt = string
export type EstimatedWordEditFraction = number | null
export type ItemIndex = number
export type LeakItemMatchType = 'exact' | 'edited' | 'decoy' | 'unmatched'
export type QuestionId = string | null
export type SchemaVersion = '1.0.0'
export type Similarity = number
export type ItemMatches = LeakItemMatch[]
export type LeakId = string
export type Limitations = string[]
export type Method = string
export type NumItems = number
export type OverallConfidence = number
export type CentreIds = string[]
/**
 * @minItems 2
 * @maxItems 2
 */
export type CredibleInterval = unknown[]
export type MatchedQuestionCount = number
export type PaperId = string
export type Posterior = number
export type SchemaVersion1 = '1.0.0'
/**
 * Matched questions found in no other candidate paper
 */
export type UniqueEvidenceCount = number
/**
 * @maxItems 3
 */
export type PaperAttributions = PaperAttribution[]
export type ReportId = string
export type SchemaVersion2 = '1.0.0'
export type MatchedQuestionCount1 = number
export type Posterior1 = number
export type SchemaVersion3 = '1.0.0'
export type SetterId = string
export type SetterAttributions = SetterAttribution[]
export type LeakSourceClass = 'single_paper' | 'mixed_papers' | 'setter_memory' | 'fabricated' | 'inconclusive'

/**
 * CENTRAL-ONLY investigation output with explicit uncertainty.
 */
export interface LeakReport {
  estimated_decoy_fraction: EstimatedDecoyFraction
  evidence_sha256: EvidenceSha256
  exam_id: ExamId
  generated_at: GeneratedAt
  item_matches: ItemMatches
  leak_id: LeakId
  limitations?: Limitations
  method: Method
  num_items: NumItems
  overall_confidence: OverallConfidence
  paper_attributions: PaperAttributions
  report_id: ReportId
  schema_version?: SchemaVersion2
  setter_attributions?: SetterAttributions
  source_class: LeakSourceClass
}
export interface LeakItemMatch {
  estimated_word_edit_fraction?: EstimatedWordEditFraction
  item_index: ItemIndex
  match_type: LeakItemMatchType
  question_id?: QuestionId
  schema_version?: SchemaVersion
  similarity: Similarity
}
export interface PaperAttribution {
  centre_ids?: CentreIds
  credible_interval: CredibleInterval
  matched_question_count: MatchedQuestionCount
  paper_id: PaperId
  posterior: Posterior
  schema_version?: SchemaVersion1
  unique_evidence_count: UniqueEvidenceCount
}
export interface SetterAttribution {
  matched_question_count: MatchedQuestionCount1
  posterior: Posterior1
  schema_version?: SchemaVersion3
  setter_id: SetterId
}
