/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/FairnessReport.v1.json */

export type AbilityLevels = number[]
export type AllConstraintsSatisfied = boolean
export type ExamId = string
export type Ability = number
export type ExpectedScore1 = number
export type PaperId = string
export type SchemaVersion = '1.0.0'
/**
 * Optional per-paper detail; may be omitted for size
 */
export type ExpectedScores = ExpectedScore[]
export type GeneratedAt = string
export type MaxAllowedSpread = number
export type MaxPairwiseOverlap = number
/**
 * Max number of papers any single question appears in
 */
export type MaxQuestionReuse = number
/**
 * Must be <= 6 to pass
 */
export type MaxSetterQuestionsInAnyPaper = number
export type MeanPairwiseOverlap = number
export type Notes = string[]
/**
 * @minItems 1
 */
export type PaperIds = string[]
export type Passed = boolean
export type ReportId = string
export type SchemaVersion1 = '1.0.0'
export type Ability1 = number
export type MaxExpectedScore = number
export type MinExpectedScore = number
export type SchemaVersion2 = '1.0.0'
export type Spread = number
export type Spreads = AbilitySpread[]

/**
 * Rasch P(correct)=1/(1+exp(-(theta-b))); expected score = sum over items.
 */
export interface FairnessReport {
  ability_levels?: AbilityLevels
  all_constraints_satisfied: AllConstraintsSatisfied
  exam_id: ExamId
  expected_scores?: ExpectedScores
  generated_at: GeneratedAt
  max_allowed_spread?: MaxAllowedSpread
  max_pairwise_overlap: MaxPairwiseOverlap
  max_question_reuse: MaxQuestionReuse
  max_setter_questions_in_any_paper: MaxSetterQuestionsInAnyPaper
  mean_pairwise_overlap: MeanPairwiseOverlap
  notes?: Notes
  paper_ids: PaperIds
  passed: Passed
  report_id: ReportId
  schema_version?: SchemaVersion1
  spreads: Spreads
}
export interface ExpectedScore {
  ability: Ability
  expected_score: ExpectedScore1
  paper_id: PaperId
  schema_version?: SchemaVersion
}
export interface AbilitySpread {
  ability: Ability1
  max_expected_score: MaxExpectedScore
  min_expected_score: MinExpectedScore
  schema_version?: SchemaVersion2
  spread: Spread
}
