"""Shared, versioned Pydantic contracts (schema v1.2.0; see docs/DECISIONS.md D014, D046).

Data classification (see docs/THREAT_MODEL.md):
  CENTRAL-ONLY   never leaves the central authority (answer keys, difficulty,
                 setter identity, unselected candidate papers, secrets).
  DISTRIBUTABLE  may be sent to centres, but only inside an EncryptedPackage
                 before release time T.
  PUBLIC         safe to publish (commitments, signatures, public keys).

Validators here only check *structural* invariants that are decidable from the
object itself. Semantic checks that need the question bank (e.g. recomputing
topic counts) belong to the owning module's verifier.
"""

from __future__ import annotations

from collections import Counter
from enum import Enum
from typing import Literal

from pydantic import Field, model_validator

from .common import (
    ABILITY_LEVELS,
    CANDIDATES_PER_CENTRE,
    LEAK_MAX_ITEMS,
    LEAK_MAX_SOURCE_PAPERS,
    LEAK_MIN_ITEMS,
    MAX_EXPECTED_SCORE_SPREAD,
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
    NUM_TOPICS,
    QUESTIONS_PER_PAPER,
    QUESTIONS_PER_TOPIC_PER_PAPER,
    TRUSTEE_THRESHOLD,
    Base64Str,
    CentreId,
    ContractModel,
    ExamId,
    PaperId,
    QuestionId,
    SetterId,
    Sha256Hex,
    TopicId,
    TrusteeId,
    UtcTimestamp,
)

# =====================================================================
# Questions — public content separated from protected metadata
# =====================================================================


class OptionLabel(str, Enum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class QuestionOption(ContractModel):
    label: OptionLabel
    text: str = Field(min_length=1, max_length=1000)


class QuestionContent(ContractModel):
    """DISTRIBUTABLE. What a candidate sees. No answer, no difficulty, no setter."""

    question_id: QuestionId
    topic_id: TopicId
    stem: str = Field(min_length=1, max_length=4000)
    options: list[QuestionOption] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def _labels_unique(self) -> "QuestionContent":
        labels = [o.label for o in self.options]
        if sorted(labels) != sorted(OptionLabel):
            raise ValueError("options must contain exactly one each of A, B, C, D")
        return self


class ProtectedQuestionMetadata(ContractModel):
    """CENTRAL-ONLY. Never included in a DistributedPaper or EncryptedPackage."""

    question_id: QuestionId
    setter_id: SetterId
    correct_option: OptionLabel
    difficulty: float = Field(ge=-4.0, le=4.0, description="Rasch item difficulty b (logits)")
    content_sha256: Sha256Hex = Field(description="SHA-256 of canonical QuestionContent JSON")


class Question(ContractModel):
    """CENTRAL-ONLY bank record = public content + protected metadata."""

    content: QuestionContent
    protected: ProtectedQuestionMetadata

    @model_validator(mode="after")
    def _ids_match(self) -> "Question":
        if self.content.question_id != self.protected.question_id:
            raise ValueError("content.question_id must equal protected.question_id")
        return self


# =====================================================================
# Papers
# =====================================================================


class PaperStatus(str, Enum):
    CANDIDATE = "candidate"
    SELECTED = "selected"
    DISCARDED = "discarded"


class Paper(ContractModel):
    """CENTRAL-ONLY paper definition (question ids + composition claims).

    topic_counts / setter_counts are claims made by the generator; the
    FairnessVerifier must recompute them from the bank.
    """

    paper_id: PaperId
    exam_id: ExamId
    status: PaperStatus = PaperStatus.CANDIDATE
    question_ids: list[QuestionId] = Field(min_length=QUESTIONS_PER_PAPER, max_length=QUESTIONS_PER_PAPER)
    topic_counts: dict[TopicId, int]
    setter_counts: dict[SetterId, int]
    generator_version: str = Field(min_length=1, max_length=64)
    generation_seed: int = Field(ge=0)
    paper_sha256: Sha256Hex = Field(description="SHA-256 of canonical ordered question_ids")

    @model_validator(mode="after")
    def _composition(self) -> "Paper":
        if len(set(self.question_ids)) != QUESTIONS_PER_PAPER:
            raise ValueError(f"paper must contain {QUESTIONS_PER_PAPER} unique questions")
        if len(self.topic_counts) != NUM_TOPICS or any(
            c != QUESTIONS_PER_TOPIC_PER_PAPER for c in self.topic_counts.values()
        ):
            raise ValueError(f"exactly {QUESTIONS_PER_TOPIC_PER_PAPER} questions per each of {NUM_TOPICS} topics")
        if sum(self.setter_counts.values()) != QUESTIONS_PER_PAPER:
            raise ValueError("setter_counts must sum to the paper length")
        if any(c > MAX_QUESTIONS_PER_SETTER_PER_PAPER or c < 1 for c in self.setter_counts.values()):
            raise ValueError(f"each listed setter must contribute 1..{MAX_QUESTIONS_PER_SETTER_PER_PAPER}")
        return self


class DistributedPaper(ContractModel):
    """DISTRIBUTABLE plaintext that is encrypted into an EncryptedPackage.

    Contains no answer key, difficulty or setter identity.
    """

    paper_id: PaperId
    exam_id: ExamId
    questions: list[QuestionContent] = Field(min_length=QUESTIONS_PER_PAPER, max_length=QUESTIONS_PER_PAPER)
    marks_per_question: Literal[1] = 1

    @model_validator(mode="after")
    def _composition(self) -> "DistributedPaper":
        ids = [q.question_id for q in self.questions]
        if len(set(ids)) != QUESTIONS_PER_PAPER:
            raise ValueError("questions must be unique")
        per_topic = Counter(q.topic_id for q in self.questions)
        if len(per_topic) != NUM_TOPICS or any(c != QUESTIONS_PER_TOPIC_PER_PAPER for c in per_topic.values()):
            raise ValueError("exactly 9 questions per each of 10 topics")
        return self


# =====================================================================
# Fairness
# =====================================================================


class ExpectedScore(ContractModel):
    paper_id: PaperId
    ability: float
    expected_score: float = Field(ge=0, le=QUESTIONS_PER_PAPER)


class AbilitySpread(ContractModel):
    ability: float
    min_expected_score: float
    max_expected_score: float
    spread: float = Field(ge=0)


class FairnessReport(ContractModel):
    """Rasch P(correct)=1/(1+exp(-(theta-b))); expected score = sum over items."""

    report_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    generated_at: UtcTimestamp
    paper_ids: list[PaperId] = Field(min_length=1)
    ability_levels: list[float] = Field(default_factory=lambda: list(ABILITY_LEVELS))
    max_allowed_spread: float = MAX_EXPECTED_SCORE_SPREAD
    spreads: list[AbilitySpread]
    expected_scores: list[ExpectedScore] = Field(
        default_factory=list, description="Optional per-paper detail; may be omitted for size"
    )
    max_setter_questions_in_any_paper: int = Field(ge=0, description="Must be <= 6 to pass")
    max_question_reuse: int = Field(ge=0, description="Max number of papers any single question appears in")
    max_pairwise_overlap: int = Field(ge=0, le=QUESTIONS_PER_PAPER)
    mean_pairwise_overlap: float = Field(ge=0, le=QUESTIONS_PER_PAPER)
    all_constraints_satisfied: bool
    passed: bool
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "FairnessReport":
        for s in self.spreads:
            if abs((s.max_expected_score - s.min_expected_score) - s.spread) > 1e-6:
                raise ValueError("spread must equal max - min")
        if self.passed:
            if not self.all_constraints_satisfied:
                raise ValueError("passed requires all_constraints_satisfied")
            if any(s.spread > self.max_allowed_spread for s in self.spreads):
                raise ValueError("passed=true but a spread exceeds max_allowed_spread")
            covered = {s.ability for s in self.spreads}
            if not set(self.ability_levels) <= covered:
                raise ValueError("passed=true requires a spread for every ability level")
        return self


# =====================================================================
# Centres and assignments
# =====================================================================


class ConnectivityStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"


class Centre(ContractModel):
    """PUBLIC centre registry entry. Holds public keys only, never secrets."""

    centre_id: CentreId
    name: str = Field(min_length=1, max_length=200)
    region: str = Field(min_length=1, max_length=100)
    connectivity_at_release: ConnectivityStatus
    x25519_public_key_b64: Base64Str = Field(description="32-byte X25519 public key")
    ed25519_verify_key_b64: Base64Str = Field(description="32-byte Ed25519 public key of the local exam server")
    credential_commitment: Sha256Hex = Field(description="SHA-256 commitment to the centre credential")


class CentreAssignment(ContractModel):
    """CENTRAL-ONLY until frozen; the frozen leaf hash is PUBLIC.

    candidate_paper_ids must never be revealed to centre authorities.
    """

    assignment_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    centre_id: CentreId
    candidate_paper_ids: list[PaperId] = Field(min_length=CANDIDATES_PER_CENTRE, max_length=CANDIDATES_PER_CENTRE)
    selection_commitment: Sha256Hex = Field(description="Commitment published before selection is revealed")
    selected_paper_id: PaperId
    frozen: bool
    frozen_at: UtcTimestamp | None = None
    merkle_leaf_sha256: Sha256Hex | None = None

    @model_validator(mode="after")
    def _selection(self) -> "CentreAssignment":
        if len(set(self.candidate_paper_ids)) != CANDIDATES_PER_CENTRE:
            raise ValueError("candidate papers must be distinct")
        if self.selected_paper_id not in self.candidate_paper_ids:
            raise ValueError("selected_paper_id must be one of candidate_paper_ids")
        if self.frozen and (self.frozen_at is None or self.merkle_leaf_sha256 is None):
            raise ValueError("frozen assignment requires frozen_at and merkle_leaf_sha256")
        return self


class AssignmentLeaf(ContractModel):
    """PUBLIC Merkle leaf for one frozen assignment (no candidate ids, no content)."""

    exam_id: ExamId
    centre_id: CentreId
    paper_sha256: Sha256Hex = Field(description="Selected paper commitment (Paper.paper_sha256)")
    package_sha256: Sha256Hex = Field(description="SHA-256 of the canonical signed EncryptedPackage")
    release_at: UtcTimestamp
    assignment_version: int = Field(ge=1, default=1)


class AssignmentProof(ContractModel):
    """PUBLIC Merkle inclusion proof. Each step is 'L:<hex>' or 'R:<hex>' (sibling side)."""

    leaf: AssignmentLeaf
    leaf_sha256: Sha256Hex
    proof: list[str]
    merkle_root_sha256: Sha256Hex


class AssignmentCommitment(ContractModel):
    """PUBLIC signed Merkle root over all frozen CentreAssignment leaves."""

    exam_id: ExamId
    num_assignments: int = Field(ge=1)
    merkle_root_sha256: Sha256Hex
    frozen_at: UtcTimestamp
    signer_key_id: str
    signature_b64: Base64Str = Field(description="Ed25519 signature by the central authority")
    chain_tx_hash: str | None = Field(default=None, description="Local blockchain anchor, if anchored")


# =====================================================================
# Encryption, approvals, release
# =====================================================================


class ReleaseContext(ContractModel):
    """Binding context. Used as AES-GCM associated data and HKDF info."""

    exam_id: ExamId
    centre_id: CentreId
    paper_id: PaperId
    release_at: UtcTimestamp
    package_id: str = Field(min_length=1, max_length=64)


class EncryptedPackage(ContractModel):
    """DISTRIBUTABLE before T. Ciphertext + PUBLIC commitments, no key material."""

    context: ReleaseContext
    algorithm: Literal["AES-256-GCM"] = "AES-256-GCM"
    kdf: Literal["HKDF-SHA256"] = "HKDF-SHA256"
    ephemeral_x25519_public_b64: Base64Str = Field(
        description="Encryptor's ephemeral X25519 public key; DH with centre credential and time-epoch key"
    )
    hkdf_salt_b64: Base64Str
    nonce_b64: Base64Str = Field(description="96-bit GCM nonce")
    ciphertext_b64: Base64Str = Field(description="Ciphertext || 128-bit tag of a DistributedPaper")
    ciphertext_sha256: Sha256Hex
    trustee_share_commitments: dict[str, Sha256Hex] = Field(
        description="trustee_id ('1'..'5') -> SHA-256 commitment to that trustee's share for this context"
    )
    time_factor_commitment: Sha256Hex = Field(
        description="SHA-256 of the time service's X25519 epoch public key for T; the 32-byte time factor "
        "revealed at T is the matching private key"
    )
    signer_key_id: str
    signature_b64: Base64Str = Field(description="Ed25519 over canonical package minus signature")
    created_at: UtcTimestamp

    @model_validator(mode="after")
    def _five_trustees(self) -> "EncryptedPackage":
        if sorted(self.trustee_share_commitments) != ["1", "2", "3", "4", "5"]:
            raise ValueError("commitments required for exactly trustees 1..5")
        return self


class ApprovalDecision(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"


class TrusteeApproval(ContractModel):
    """PUBLIC signed approval statement from one of the five trustees."""

    approval_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    trustee_id: TrusteeId
    decision: ApprovalDecision
    scope_centre_ids: list[CentreId] | Literal["ALL"] = "ALL"
    statement_sha256: Sha256Hex = Field(description="SHA-256 of the canonical statement being signed")
    signed_at: UtcTimestamp
    trustee_key_id: str
    signature_b64: Base64Str


class TokenShare(ContractModel):
    trustee_id: TrusteeId
    share_hex: str = Field(pattern=r"^[0-9a-f]{32}$", description="16-byte Shamir share")


class ReleaseToken(ContractModel):
    """Compact offline release token (structured view).

    Binary layout (big-endian), 99 bytes raw / 132 bytes Base64:
      header 16 B : version u8 | flags u8 | exam_short u16 | centre_index u16 |
                    paper_index u16 | release_epoch u32 | context_tag 4 B
      shares 51 B : 3 x (trustee_id u8 | share 16 B)
      time   32 B : time-release factor
    See backend/schemas/token_codec.py. Authenticity is NOT carried inline
    (no room for a signature); each component is checked against the signed
    commitments in the preloaded EncryptedPackage.
    """

    version: int = Field(ge=1, le=255, default=1)
    flags: int = Field(ge=0, le=255, default=0)
    exam_short_id: int = Field(ge=0, le=0xFFFF)
    centre_index: int = Field(ge=1, le=0xFFFF)
    paper_index: int = Field(ge=1, le=0xFFFF)
    release_epoch: int = Field(ge=0, le=0xFFFFFFFF, description="Unix seconds of T")
    context_tag_hex: str = Field(pattern=r"^[0-9a-f]{8}$", description="Truncated SHA-256 of ReleaseContext")
    shares: list[TokenShare] = Field(min_length=TRUSTEE_THRESHOLD, max_length=TRUSTEE_THRESHOLD)
    time_factor_hex: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _distinct_trustees(self) -> "ReleaseToken":
        if len({s.trustee_id for s in self.shares}) != TRUSTEE_THRESHOLD:
            raise ValueError("token shares must come from distinct trustees")
        return self


# =====================================================================
# Audit
# =====================================================================


class AuditAction(str, Enum):
    QUESTION_BANK_LOADED = "question_bank_loaded"
    PAPERS_GENERATED = "papers_generated"
    FAIRNESS_VERIFIED = "fairness_verified"
    SELECTION_COMMITTED = "selection_committed"
    ASSIGNMENTS_FROZEN = "assignments_frozen"
    PACKAGE_ENCRYPTED = "package_encrypted"
    PACKAGE_DISTRIBUTED = "package_distributed"
    TRUSTEE_APPROVED = "trustee_approved"
    TRUSTEE_REJECTED = "trustee_rejected"
    TIME_FACTOR_PUBLISHED = "time_factor_published"
    RELEASE_ONLINE = "release_online"
    RELEASE_OFFLINE_TOKEN_ISSUED = "release_offline_token_issued"
    PACKAGE_DECRYPTED = "package_decrypted"
    DECRYPT_REJECTED = "decrypt_rejected"
    LEAK_INVESTIGATED = "leak_investigated"
    COMPLIANCE_RUN = "compliance_run"
    # --- added in v1.1.0 ---
    EXAM_CREATED = "exam_created"
    CENTRE_REGISTERED = "centre_registered"
    PAPERS_ALLOCATED = "papers_allocated"
    SELECTION_CONFIRMED = "selection_confirmed"
    SELECTION_FALLBACK = "selection_fallback"
    STATE_CHANGED = "state_changed"
    TIME_EPOCH_REGISTERED = "time_epoch_registered"
    CENTRE_AUTHENTICATED = "centre_authenticated"
    AUTH_REJECTED = "auth_rejected"
    INVALID_TOKEN = "invalid_token"
    INTEGRITY_FAILURE = "integrity_failure"
    CANDIDATE_SESSION = "candidate_session"
    CANDIDATE_RESPONSE = "candidate_response"
    CONNECTIVITY_CHANGED = "connectivity_changed"
    AUDIT_SYNCED = "audit_synced"
    CHAIN_ANCHORED = "chain_anchored"
    CHECKPOINT_CREATED = "checkpoint_created"
    FORENSIC_EVIDENCE = "forensic_evidence"


class AuditEvent(ContractModel):
    """PUBLIC signed, hash-chained audit record (one chain per actor_id).

    event_sha256 = SHA-256(domain || canonical body), where body is every field
    except event_sha256, signature_b64 and received_at. signature_b64 is the
    actor's Ed25519 signature over event_sha256. `timestamp` is the actor's
    local clock; `received_at` is assigned by the central authority on receipt
    and is NOT covered by the actor's signature.
    """

    event_id: str = Field(min_length=1, max_length=64)
    sequence: int = Field(ge=0)
    timestamp: UtcTimestamp
    exam_id: ExamId
    centre_id: CentreId | None = None
    actor_type: Literal["central", "trustee", "centre", "time_service", "investigator", "system"]
    actor_id: str = Field(min_length=1, max_length=64)
    action: AuditAction
    subject_ids: list[str] = Field(default_factory=list)
    details: dict[str, str | int | float | bool | None] = Field(
        default_factory=dict, description="Non-sensitive summary; never keys, shares, tokens or paper content"
    )
    payload_sha256: Sha256Hex
    prev_event_sha256: Sha256Hex
    event_sha256: Sha256Hex
    signer_key_id: str | None = None
    signature_b64: Base64Str | None = None
    received_at: UtcTimestamp | None = None


# =====================================================================
# Leak intelligence
# =====================================================================


class LeakSubmission(ContractModel):
    """Input to forensic investigation: 20..90 leaked item texts."""

    leak_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    received_at: UtcTimestamp
    source_description: str = Field(default="", max_length=1000)
    items: list[str] = Field(min_length=LEAK_MIN_ITEMS, max_length=LEAK_MAX_ITEMS)


class LeakItemMatchType(str, Enum):
    EXACT = "exact"
    EDITED = "edited"  # within word-edit tolerance
    DECOY = "decoy"  # likely fabricated / not in bank
    UNMATCHED = "unmatched"


class LeakItemMatch(ContractModel):
    item_index: int = Field(ge=0, lt=LEAK_MAX_ITEMS)
    match_type: LeakItemMatchType
    question_id: QuestionId | None = None
    similarity: float = Field(ge=0, le=1)
    estimated_word_edit_fraction: float | None = Field(default=None, ge=0, le=1)


class LeakSourceClass(str, Enum):
    SINGLE_PAPER = "single_paper"
    MIXED_PAPERS = "mixed_papers"
    SETTER_MEMORY = "setter_memory"
    FABRICATED = "fabricated"
    INCONCLUSIVE = "inconclusive"


class ScoreKind(str, Enum):
    """v1.2.0 (D046): what an attribution score IS. Only a calibrated posterior is a probability."""

    HEURISTIC_SCORE = "heuristic_score"
    CALIBRATED_POSTERIOR = "calibrated_posterior"


class HeuristicScore(ContractModel):
    """Uncalibrated ranking score in [0, 1]. NOT a probability: no posterior, no credible interval.
    Consumers must not render it as a percentage chance, likelihood or guilt."""

    value: float = Field(ge=0, le=1)
    method: str = Field(min_length=1, max_length=128, description="How the score was computed")
    calibration_status: Literal["uncalibrated"] = "uncalibrated"


class CalibratedPosterior(ContractModel):
    """A probability whose calibration was measured on held-out data identified by calibration_reference."""

    probability: float = Field(ge=0, le=1)
    credible_interval: tuple[float, float]
    credible_level: float = Field(gt=0, lt=1, description="e.g. 0.9 for a 90% interval")
    calibration_reference: str = Field(min_length=1, max_length=128,
                                       description="Id of the held-out calibration evaluation (ECE/Brier report)")

    @model_validator(mode="after")
    def _interval(self) -> "CalibratedPosterior":
        lo, hi = self.credible_interval
        if not (0 <= lo <= self.probability <= hi <= 1):
            raise ValueError("credible_interval must satisfy 0 <= lo <= probability <= hi <= 1")
        return self


def _check_score(obj) -> None:
    h, c = obj.heuristic_score, obj.calibrated_posterior
    if obj.score_kind is ScoreKind.HEURISTIC_SCORE and (h is None or c is not None):
        raise ValueError("score_kind=heuristic_score requires heuristic_score and forbids calibrated_posterior")
    if obj.score_kind is ScoreKind.CALIBRATED_POSTERIOR and (c is None or h is not None):
        raise ValueError("score_kind=calibrated_posterior requires calibrated_posterior and forbids heuristic_score")


class PaperAttribution(ContractModel):
    paper_id: PaperId
    centre_ids: list[CentreId] = Field(default_factory=list)
    matched_question_count: int = Field(ge=0, le=QUESTIONS_PER_PAPER)
    unique_evidence_count: int = Field(ge=0, description="Matched questions found in no other candidate paper")
    # --- v1.2.0 (D046): replaces `posterior` + `credible_interval` ---
    score_kind: ScoreKind
    heuristic_score: HeuristicScore | None = None
    calibrated_posterior: CalibratedPosterior | None = None

    @model_validator(mode="after")
    def _score(self) -> "PaperAttribution":
        _check_score(self)
        return self


class SetterAttribution(ContractModel):
    setter_id: SetterId
    matched_question_count: int = Field(ge=0)
    # --- v1.2.0 (D046): replaces `posterior` ---
    score_kind: ScoreKind
    heuristic_score: HeuristicScore | None = None
    calibrated_posterior: CalibratedPosterior | None = None

    @model_validator(mode="after")
    def _score(self) -> "SetterAttribution":
        _check_score(self)
        return self


class LeakReport(ContractModel):
    """CENTRAL-ONLY investigation output with explicit uncertainty."""

    report_id: str = Field(min_length=1, max_length=64)
    leak_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    generated_at: UtcTimestamp
    num_items: int = Field(ge=LEAK_MIN_ITEMS, le=LEAK_MAX_ITEMS)
    item_matches: list[LeakItemMatch]
    estimated_decoy_fraction: float = Field(ge=0, le=1)
    source_class: LeakSourceClass
    paper_attributions: list[PaperAttribution] = Field(max_length=LEAK_MAX_SOURCE_PAPERS)
    setter_attributions: list[SetterAttribution] = Field(default_factory=list)
    overall_confidence: float = Field(ge=0, le=1)
    method: str = Field(min_length=1, max_length=200)
    limitations: list[str] = Field(default_factory=list)
    evidence_sha256: Sha256Hex
    # --- v1.2.0 (D046) ---
    score_kind: ScoreKind = Field(description="Kind of every attribution score in this report")

    @model_validator(mode="after")
    def _consistent(self) -> "LeakReport":
        if len(self.item_matches) != self.num_items:
            raise ValueError("item_matches must cover every leaked item")
        kinds = {a.score_kind for a in [*self.paper_attributions, *self.setter_attributions]}
        if kinds - {self.score_kind}:
            raise ValueError("every attribution's score_kind must equal the report's score_kind")
        return self


# =====================================================================
# Compliance
# =====================================================================


class CheckStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    PENDING = "pending"
    NOT_APPLICABLE = "not_applicable"


class ComplianceCheck(ContractModel):
    requirement_id: str = Field(pattern=r"^R[0-9]{2}$")
    description: str
    status: CheckStatus
    measured_value: str | None = None
    threshold: str | None = None
    evidence: str = ""
    test_ref: str | None = None


class ComplianceResult(ContractModel):
    run_id: str = Field(min_length=1, max_length=64)
    exam_id: ExamId
    generated_at: UtcTimestamp
    checks: list[ComplianceCheck] = Field(min_length=1)
    overall_status: CheckStatus

    @model_validator(mode="after")
    def _overall(self) -> "ComplianceResult":
        statuses = {c.status for c in self.checks}
        if CheckStatus.FAIL in statuses:
            expected = CheckStatus.FAIL
        elif CheckStatus.PENDING in statuses:
            expected = CheckStatus.PENDING
        else:
            expected = CheckStatus.PASS
        if self.overall_status != expected:
            raise ValueError(f"overall_status must be {expected.value} given the checks")
        return self


# Registry used by JSON-schema export, the /api/v1/schemas endpoint and tests.
CONTRACT_MODELS: dict[str, type[ContractModel]] = {
    "Question": Question,
    "QuestionContent": QuestionContent,
    "ProtectedQuestionMetadata": ProtectedQuestionMetadata,
    "Paper": Paper,
    "DistributedPaper": DistributedPaper,
    "FairnessReport": FairnessReport,
    "Centre": Centre,
    "CentreAssignment": CentreAssignment,
    "AssignmentCommitment": AssignmentCommitment,
    "AssignmentLeaf": AssignmentLeaf,
    "AssignmentProof": AssignmentProof,
    "ReleaseContext": ReleaseContext,
    "EncryptedPackage": EncryptedPackage,
    "TrusteeApproval": TrusteeApproval,
    "ReleaseToken": ReleaseToken,
    "AuditEvent": AuditEvent,
    "LeakSubmission": LeakSubmission,
    "LeakReport": LeakReport,
    "ComplianceResult": ComplianceResult,
}
