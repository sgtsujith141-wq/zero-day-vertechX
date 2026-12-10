"""Deterministic SYNTHETIC example objects for every shared contract.

These feed tests/fixtures/*.json. Everything here is fake:
  * question text is placeholder text, not real exam content;
  * keys / signatures / shares are derived from SHA-256 of labels and are
    NOT valid cryptographic material — never use them for real security.
Regenerate fixtures with:  python -m backend.schemas.export
"""

from __future__ import annotations

import base64
import hashlib
from collections import Counter

from .canonical import canonical_sha256, sha256_hex
from .common import ContractModel
from .models import (
    AbilitySpread,
    ApprovalDecision,
    AssignmentCommitment,
    AssignmentLeaf,
    AssignmentProof,
    AuditAction,
    AuditEvent,
    Centre,
    CentreAssignment,
    CheckStatus,
    ComplianceCheck,
    ComplianceResult,
    ConnectivityStatus,
    DistributedPaper,
    EncryptedPackage,
    FairnessReport,
    LeakItemMatch,
    LeakItemMatchType,
    LeakReport,
    LeakSourceClass,
    LeakSubmission,
    OptionLabel,
    Paper,
    HeuristicScore,
    PaperAttribution,
    ScoreKind,
    ProtectedQuestionMetadata,
    Question,
    QuestionContent,
    QuestionOption,
    ReleaseContext,
    ReleaseToken,
    SetterAttribution,
    TokenShare,
    TrusteeApproval,
)

EXAM = "EX-DEMO2026"
T_RELEASE = "2026-12-12T09:00:00Z"
NOW = "2026-12-10T12:00:00Z"
ZERO_HASH = "0" * 64


def _fake_bytes(label: str, n: int) -> bytes:
    out = b""
    i = 0
    while len(out) < n:
        out += hashlib.sha256(f"FIXTURE-NOT-A-SECRET|{label}|{i}".encode()).digest()
        i += 1
    return out[:n]


def _b64(label: str, n: int) -> str:
    return base64.b64encode(_fake_bytes(label, n)).decode()


def _hex(label: str, n: int) -> str:
    return _fake_bytes(label, n).hex()


def _content(qnum: int) -> QuestionContent:
    topic = f"T{((qnum - 1) % 10) + 1:02d}"
    return QuestionContent(
        question_id=f"Q{qnum:04d}",
        topic_id=topic,
        stem=f"[SYNTHETIC] Placeholder question {qnum} for topic {topic}. Which option is correct?",
        options=[QuestionOption(label=l, text=f"Synthetic option {l.value} for Q{qnum:04d}") for l in OptionLabel],
    )


def example_question(qnum: int = 1) -> Question:
    content = _content(qnum)
    return Question(
        content=content,
        protected=ProtectedQuestionMetadata(
            question_id=content.question_id,
            setter_id=f"S{((qnum - 1) // 75) + 1:02d}",
            correct_option=list(OptionLabel)[qnum % 4],
            difficulty=round(((qnum * 37) % 400) / 100 - 2.0, 2),
            content_sha256=canonical_sha256(content),
        ),
    )


# 90 questions: Q0001..Q0090 cycle through T01..T10 -> exactly 9 per topic.
_PAPER_QNUMS = list(range(1, 91))
# Synthetic setter attribution for the example Paper: 15 setters x 6 questions.
_PAPER_SETTERS = [f"S{(i // 6) + 1:02d}" for i in range(90)]


def example_paper() -> Paper:
    qids = [f"Q{n:04d}" for n in _PAPER_QNUMS]
    return Paper(
        paper_id="P0001",
        exam_id=EXAM,
        question_ids=qids,
        topic_counts=dict(Counter(_content(n).topic_id for n in _PAPER_QNUMS)),
        setter_counts=dict(Counter(_PAPER_SETTERS)),
        generator_version="fixture-0",
        generation_seed=42,
        paper_sha256=sha256_hex(",".join(qids).encode()),
    )


def example_distributed_paper() -> DistributedPaper:
    return DistributedPaper(paper_id="P0001", exam_id=EXAM, questions=[_content(n) for n in _PAPER_QNUMS])


def example_fairness_report() -> FairnessReport:
    spreads = [
        AbilitySpread(ability=-1.0, min_expected_score=24.10, max_expected_score=24.42, spread=0.32),
        AbilitySpread(ability=0.0, min_expected_score=44.80, max_expected_score=45.15, spread=0.35),
        AbilitySpread(ability=1.0, min_expected_score=65.70, max_expected_score=66.01, spread=0.31),
    ]
    return FairnessReport(
        report_id="FR-0001",
        exam_id=EXAM,
        generated_at=NOW,
        paper_ids=["P0001", "P0002", "P0003"],
        spreads=spreads,
        max_setter_questions_in_any_paper=6,
        max_question_reuse=3,
        max_pairwise_overlap=12,
        mean_pairwise_overlap=2.7,
        all_constraints_satisfied=True,
        passed=True,
        notes=["SYNTHETIC fixture values; not computed from a real bank."],
    )


def example_centre() -> Centre:
    return Centre(
        centre_id="C001",
        name="Synthetic Centre 001",
        region="Region-A",
        connectivity_at_release=ConnectivityStatus.OFFLINE,
        x25519_public_key_b64=_b64("C001-x25519-pub", 32),
        ed25519_verify_key_b64=_b64("C001-ed25519-pub", 32),
        credential_commitment=_hex("C001-credential-commitment", 32),
    )


def example_centre_assignment() -> CentreAssignment:
    return CentreAssignment(
        assignment_id="A-C001",
        exam_id=EXAM,
        centre_id="C001",
        candidate_paper_ids=["P0001", "P0002", "P0003"],
        selection_commitment=_hex("C001-selection-commitment", 32),
        selected_paper_id="P0002",
        frozen=True,
        frozen_at=NOW,
        merkle_leaf_sha256=_hex("C001-leaf", 32),
    )


def example_assignment_commitment() -> AssignmentCommitment:
    return AssignmentCommitment(
        exam_id=EXAM,
        num_assignments=500,
        merkle_root_sha256=_hex("merkle-root", 32),
        frozen_at=NOW,
        signer_key_id="central-ed25519-fixture",
        signature_b64=_b64("assignment-root-sig", 64),
        chain_tx_hash=None,
    )


def example_assignment_leaf() -> AssignmentLeaf:
    return AssignmentLeaf(
        exam_id=EXAM,
        centre_id="C001",
        paper_sha256=_hex("P0002-paper-sha", 32),
        package_sha256=_hex("PKG-C001-package-sha", 32),
        release_at=T_RELEASE,
    )


def example_assignment_proof() -> AssignmentProof:
    return AssignmentProof(
        leaf=example_assignment_leaf(),
        leaf_sha256=_hex("C001-leaf", 32),
        proof=["R:" + _hex("sib-0", 32), "L:" + _hex("sib-1", 32)],
        merkle_root_sha256=_hex("merkle-root", 32),
    )


def example_release_context() -> ReleaseContext:
    return ReleaseContext(exam_id=EXAM, centre_id="C001", paper_id="P0002", release_at=T_RELEASE, package_id="PKG-C001")


def example_encrypted_package() -> EncryptedPackage:
    ct = _fake_bytes("PKG-C001-ciphertext", 256)
    return EncryptedPackage(
        context=example_release_context(),
        ephemeral_x25519_public_b64=_b64("PKG-C001-ephemeral-pub", 32),
        hkdf_salt_b64=_b64("PKG-C001-salt", 32),
        nonce_b64=_b64("PKG-C001-nonce", 12),
        ciphertext_b64=base64.b64encode(ct).decode(),
        ciphertext_sha256=sha256_hex(ct),
        trustee_share_commitments={str(i): _hex(f"PKG-C001-share-commit-{i}", 32) for i in range(1, 6)},
        time_factor_commitment=_hex("PKG-C001-time-commit", 32),
        signer_key_id="central-ed25519-fixture",
        signature_b64=_b64("PKG-C001-sig", 64),
        created_at=NOW,
    )


def example_trustee_approval() -> TrusteeApproval:
    return TrusteeApproval(
        approval_id="TA-1",
        exam_id=EXAM,
        trustee_id=1,
        decision=ApprovalDecision.APPROVE,
        statement_sha256=_hex("TA-1-statement", 32),
        signed_at=NOW,
        trustee_key_id="trustee-1-ed25519-fixture",
        signature_b64=_b64("TA-1-sig", 64),
    )


def example_release_token() -> ReleaseToken:
    return ReleaseToken(
        exam_short_id=2026,
        centre_index=1,
        paper_index=2,
        release_epoch=1797066000,  # 2026-12-12T09:00:00Z
        context_tag_hex=_hex("C001-context-tag", 4),
        shares=[TokenShare(trustee_id=i, share_hex=_hex(f"C001-share-{i}", 16)) for i in (1, 3, 5)],
        time_factor_hex=_hex("time-factor-T", 32),
    )


def example_audit_event() -> AuditEvent:
    payload = example_assignment_commitment()
    payload_hash = canonical_sha256(payload)
    body = {"sequence": 0, "action": "assignments_frozen", "payload_sha256": payload_hash, "prev": ZERO_HASH}
    return AuditEvent(
        event_id="EV-000000",
        sequence=0,
        timestamp=NOW,
        exam_id=EXAM,
        actor_type="central",
        actor_id="central-authority",
        action=AuditAction.ASSIGNMENTS_FROZEN,
        subject_ids=["EX-DEMO2026"],
        payload_sha256=payload_hash,
        prev_event_sha256=ZERO_HASH,
        event_sha256=canonical_sha256(body),
    )


def example_leak_submission() -> LeakSubmission:
    return LeakSubmission(
        leak_id="LK-0001",
        exam_id=EXAM,
        received_at=NOW,
        source_description="SYNTHETIC fixture: 20 items, 2 decoys",
        items=[_content(n).stem for n in range(1, 19)]
        + ["[SYNTHETIC] Decoy item alpha?", "[SYNTHETIC] Decoy item beta?"],
    )


def example_leak_report() -> LeakReport:
    matches = [
        LeakItemMatch(item_index=i, match_type=LeakItemMatchType.EXACT, question_id=f"Q{i + 1:04d}", similarity=1.0)
        for i in range(18)
    ] + [
        LeakItemMatch(item_index=18, match_type=LeakItemMatchType.DECOY, similarity=0.12),
        LeakItemMatch(item_index=19, match_type=LeakItemMatchType.DECOY, similarity=0.09),
    ]
    return LeakReport(
        report_id="LR-0001",
        leak_id="LK-0001",
        exam_id=EXAM,
        generated_at=NOW,
        num_items=20,
        item_matches=matches,
        estimated_decoy_fraction=0.10,
        source_class=LeakSourceClass.SINGLE_PAPER,
        paper_attributions=[
            PaperAttribution(
                paper_id="P0002",
                centre_ids=["C001"],
                matched_question_count=18,
                unique_evidence_count=6,
                score_kind=ScoreKind.HEURISTIC_SCORE,
                heuristic_score=HeuristicScore(value=0.93, method="SYNTHETIC fixture ranking score"),
            )
        ],
        setter_attributions=[SetterAttribution(setter_id="S01", matched_question_count=18,
                                               score_kind=ScoreKind.HEURISTIC_SCORE,
                                               heuristic_score=HeuristicScore(value=0.05, method="SYNTHETIC fixture"))],
        score_kind=ScoreKind.HEURISTIC_SCORE,
        overall_confidence=0.9,
        method="SYNTHETIC fixture",
        limitations=["Fixture only; not produced by the forensic engine."],
        evidence_sha256=_hex("LR-0001-evidence", 32),
    )


def example_compliance_result() -> ComplianceResult:
    return ComplianceResult(
        run_id="CR-0001",
        exam_id=EXAM,
        generated_at=NOW,
        checks=[
            ComplianceCheck(
                requirement_id="R14",
                description="Offline release payload <= 200 bytes",
                status=CheckStatus.PASS,
                measured_value="132 bytes (Base64 codec layout only)",
                threshold="<= 200 bytes",
                test_ref="tests/test_token_codec.py",
            ),
            ComplianceCheck(
                requirement_id="R08",
                description="Expected-score spread <= 0.5 at abilities -1, 0, +1",
                status=CheckStatus.PENDING,
                threshold="<= 0.5 marks",
            ),
        ],
        overall_status=CheckStatus.PENDING,
    )


def build_examples() -> dict[str, ContractModel]:
    """Return {fixture_name: model_instance}. Fixture name == snake_case file stem."""
    return {
        "question": example_question(),
        "question_content": example_question().content,
        "protected_question_metadata": example_question().protected,
        "paper": example_paper(),
        "distributed_paper": example_distributed_paper(),
        "fairness_report": example_fairness_report(),
        "centre": example_centre(),
        "centre_assignment": example_centre_assignment(),
        "assignment_commitment": example_assignment_commitment(),
        "assignment_leaf": example_assignment_leaf(),
        "assignment_proof": example_assignment_proof(),
        "release_context": example_release_context(),
        "encrypted_package": example_encrypted_package(),
        "trustee_approval": example_trustee_approval(),
        "release_token": example_release_token(),
        "audit_event": example_audit_event(),
        "leak_submission": example_leak_submission(),
        "leak_report": example_leak_report(),
        "compliance_result": example_compliance_result(),
    }


# fixture name -> contract model name in CONTRACT_MODELS
FIXTURE_MODEL = {
    "question": "Question",
    "question_content": "QuestionContent",
    "protected_question_metadata": "ProtectedQuestionMetadata",
    "paper": "Paper",
    "distributed_paper": "DistributedPaper",
    "fairness_report": "FairnessReport",
    "centre": "Centre",
    "centre_assignment": "CentreAssignment",
    "assignment_commitment": "AssignmentCommitment",
    "assignment_leaf": "AssignmentLeaf",
    "assignment_proof": "AssignmentProof",
    "release_context": "ReleaseContext",
    "encrypted_package": "EncryptedPackage",
    "trustee_approval": "TrusteeApproval",
    "release_token": "ReleaseToken",
    "audit_event": "AuditEvent",
    "leak_submission": "LeakSubmission",
    "leak_report": "LeakReport",
    "compliance_result": "ComplianceResult",
}
