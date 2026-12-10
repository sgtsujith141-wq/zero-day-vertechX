"""Tests for GhostBrain risk assessment dimensions and decision policy engine."""

from __future__ import annotations

from backend.leak_intelligence.brain.audit import AuditVerificationStatus
from backend.leak_intelligence.brain.correlation import CorrelationEngine
from backend.leak_intelligence.brain.events import EventCategory, ProvenanceStatus, SecurityEvent
from backend.leak_intelligence.brain.policy import (
    DecisionEngine,
    ExecutionStatus,
    RecommendationActionType,
    RecommendationStatus,
)
from backend.leak_intelligence.brain.risk import RiskAssessor, SeverityLevel
from backend.schemas.models import LeakItemMatch, LeakItemMatchType, LeakReport, LeakSourceClass, ScoreKind


def _dummy_report(source_class: LeakSourceClass, conf: float = 0.85, n: int = 20) -> LeakReport:
    return LeakReport(
        report_id="LR-TEST",
        leak_id="LK-TEST",
        exam_id="EX-DEMO2026",
        generated_at="2026-12-10T12:00:00Z",
        num_items=n,
        item_matches=[
            LeakItemMatch(
                item_index=i,
                match_type=LeakItemMatchType.EXACT if source_class != LeakSourceClass.FABRICATED else LeakItemMatchType.DECOY,
                question_id=f"Q{i + 1:04d}" if source_class != LeakSourceClass.FABRICATED else None,
                similarity=1.0 if source_class != LeakSourceClass.FABRICATED else 0.1,
            )
            for i in range(n)
        ],
        estimated_decoy_fraction=0.0 if source_class != LeakSourceClass.FABRICATED else 1.0,
        source_class=source_class,
        paper_attributions=[],
        setter_attributions=[],
        overall_confidence=conf,
        method="ghosttrace-v1.0.0",
        limitations=["Synthetic test"],
        evidence_sha256="c" * 64,
        score_kind=ScoreKind.HEURISTIC_SCORE,
    )


def test_camera_alone_and_unverified_anonymous_claim_not_critical() -> None:
    assessor = RiskAssessor()
    corr = CorrelationEngine().correlate("EX-DEMO2026", [])

    cam_ev = SecurityEvent(
        event_id="EV-CAM",
        exam_id="EX-DEMO2026",
        category=EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED,
        source_component="centre-sec",
        source_event_id="C-1",
        centre_id="C142",
        received_at="2026-12-10T12:00:00Z",
        provenance=ProvenanceStatus.VERIFIED_INTERNAL,
    )
    r_cam = assessor.assess(events=[cam_ev], correlation=corr)
    assert r_cam.overall_severity == SeverityLevel.LOW
    assert r_cam.disclosure_timing == "unknown"

    anon_ev = SecurityEvent(
        event_id="EV-ANON",
        exam_id="EX-DEMO2026",
        category=EventCategory.ANONYMOUS_TIP_RECEIVED,
        source_component="tip-portal",
        source_event_id="A-1",
        received_at="2026-12-10T12:00:00Z",
        provenance=ProvenanceStatus.UNVERIFIED_EXTERNAL,
    )
    r_anon = assessor.assess(
        events=[anon_ev],
        correlation=corr,
        leak_report=_dummy_report(LeakSourceClass.INCONCLUSIVE, conf=0.35),
        exposure_dict={"matched_original_questions": 5, "affected_centres": ["C001"]},
    )
    assert r_anon.overall_severity == SeverityLevel.MEDIUM
    assert r_anon.overall_severity != SeverityLevel.CRITICAL


def test_verified_pre_release_disclosure_and_severity_vs_confidence_separation() -> None:
    assessor = RiskAssessor()
    corr = CorrelationEngine().correlate("EX-DEMO2026", [])
    pre_ev = SecurityEvent(
        event_id="EV-PRE",
        exam_id="EX-DEMO2026",
        category=EventCategory.PRE_RELEASE_ACCESS_ATTEMPT,
        source_component="vault",
        source_event_id="V-1",
        received_at="2026-12-10T12:00:00Z",
        provenance=ProvenanceStatus.VERIFIED_INTERNAL,
    )
    # Small verified pre-release leak -> CRITICAL even if attribution is inconclusive
    r = assessor.assess(
        events=[pre_ev],
        correlation=corr,
        leak_report=_dummy_report(LeakSourceClass.INCONCLUSIVE, conf=0.30),
        exposure_dict={"matched_original_questions": 6, "affected_centres": ["C001"]},
        verified_pre_release=True,
    )
    assert r.overall_severity == SeverityLevel.CRITICAL
    assert r.attribution_confidence == "low"
    assert r.disclosure_timing == "verified_pre_release"


def test_release_token_issuance_is_not_confirmed_decryption_or_corroboration() -> None:
    event = SecurityEvent(
        event_id="EV-TOKEN",
        exam_id="EX-DEMO2026",
        category=EventCategory.RELEASE_TOKEN_ISSUED,
        source_component="m1-audit",
        source_event_id="AUD-TOKEN",
        received_at="2026-12-10T12:00:00Z",
        provenance=ProvenanceStatus.VERIFIED_INTERNAL,
    )
    result = RiskAssessor().assess(
        events=[event],
        correlation=CorrelationEngine().correlate("EX-DEMO2026", [event]),
        leak_report=_dummy_report(LeakSourceClass.SINGLE_PAPER, n=20),
        exposure_dict={"matched_original_questions": 5, "affected_centres": ["C001"]},
    )
    assert result.disclosure_timing == "unknown"
    assert result.evidence_completeness == "partial_missing_release_records"
    assert result.overall_severity == SeverityLevel.MEDIUM
    assert not any("internal corroborating" in reason for reason in result.reasons)


def test_unconfirmed_decryption_event_does_not_establish_disclosure_timing() -> None:
    event = SecurityEvent(
        event_id="EV-DECRYPT-CLAIM",
        exam_id="EX-DEMO2026",
        category=EventCategory.DECRYPTION_UNCONFIRMED,
        source_component="m1-audit",
        source_event_id="AUD-DECRYPT",
        received_at="2026-12-10T12:00:00Z",
        provenance=ProvenanceStatus.VERIFIED_INTERNAL,
    )
    result = RiskAssessor().assess(
        events=[event],
        correlation=CorrelationEngine().correlate("EX-DEMO2026", [event]),
    )
    assert result.disclosure_timing == "unknown"


def test_recommendations_require_authorization_and_never_claim_executed() -> None:
    assessor = RiskAssessor()
    corr = CorrelationEngine().correlate("EX-DEMO2026", [])
    r = assessor.assess(
        events=[],
        correlation=corr,
        leak_report=_dummy_report(LeakSourceClass.SINGLE_PAPER, conf=0.9),
        exposure_dict={"matched_original_questions": 25, "affected_centres": ["C001", "C002", "C003"]},
        audit_status=AuditVerificationStatus("chain_invalid", "checkpoint_unavailable", False, ()),
    )
    recs = DecisionEngine().recommend(incident_id="INC-1", events=[], assessment=r)
    types = {rec.action_type for rec in recs}
    assert RecommendationActionType.ESCALATE_FOR_HUMAN_REVIEW in types
    assert RecommendationActionType.VERIFY_AUDIT_INTEGRITY in types
    for rec in recs:
        assert rec.execution_status == ExecutionStatus.NOT_EXECUTED
        assert rec.recommendation_status == RecommendationStatus.PROPOSED
        assert rec.authorization_required
