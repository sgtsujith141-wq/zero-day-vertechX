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
export type SchemaVersion = '1.2.0'
export type Similarity = number
export type ItemMatches = LeakItemMatch[]
export type LeakId = string
export type Limitations = string[]
export type Method = string
export type NumItems = number
export type OverallConfidence = number
/**
 * Id of the held-out calibration evaluation (ECE/Brier report)
 */
export type CalibrationReference = string
/**
 * @minItems 2
 * @maxItems 2
 */
export type CredibleInterval = unknown[]
/**
 * e.g. 0.9 for a 90% interval
 */
export type CredibleLevel = number
export type Probability = number
export type SchemaVersion1 = '1.2.0'
export type CentreIds = string[]
export type CalibrationStatus = 'uncalibrated'
/**
 * How the score was computed
 */
export type Method1 = string
export type SchemaVersion2 = '1.2.0'
export type Value = number
export type MatchedQuestionCount = number
export type PaperId = string
export type SchemaVersion3 = '1.2.0'
/**
 * v1.2.0 (D046): what an attribution score IS. Only a calibrated posterior is a probability.
 */
export type ScoreKind = 'heuristic_score' | 'calibrated_posterior'
/**
 * Matched questions found in no other candidate paper
 */
export type UniqueEvidenceCount = number
/**
 * @maxItems 3
 */
export type PaperAttributions = PaperAttribution[]
export type ReportId = string
export type SchemaVersion4 = '1.2.0'
/**
 * v1.2.0 (D046): what an attribution score IS. Only a calibrated posterior is a probability.
 */
export type ScoreKind1 = 'heuristic_score' | 'calibrated_posterior'
export type MatchedQuestionCount1 = number
export type SchemaVersion5 = '1.2.0'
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
  schema_version?: SchemaVersion4
  score_kind: ScoreKind1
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
  calibrated_posterior?: CalibratedPosterior | null
  centre_ids?: CentreIds
  heuristic_score?: HeuristicScore | null
  matched_question_count: MatchedQuestionCount
  paper_id: PaperId
  schema_version?: SchemaVersion3
  score_kind: ScoreKind
  unique_evidence_count: UniqueEvidenceCount
}
/**
 * A probability whose calibration was measured on held-out data identified by calibration_reference.
 */
export interface CalibratedPosterior {
  calibration_reference: CalibrationReference
  credible_interval: CredibleInterval
  credible_level: CredibleLevel
  probability: Probability
  schema_version?: SchemaVersion1
}
/**
 * Uncalibrated ranking score in [0, 1]. NOT a probability: no posterior, no credible interval.
 * Consumers must not render it as a percentage chance, likelihood or guilt.
 */
export interface HeuristicScore {
  calibration_status?: CalibrationStatus
  method: Method1
  schema_version?: SchemaVersion2
  value: Value
}
export interface SetterAttribution {
  calibrated_posterior?: CalibratedPosterior | null
  heuristic_score?: HeuristicScore | null
  matched_question_count: MatchedQuestionCount1
  schema_version?: SchemaVersion5
  score_kind: ScoreKind
  setter_id: SetterId
}
