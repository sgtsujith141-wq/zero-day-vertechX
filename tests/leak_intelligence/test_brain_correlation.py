"""Tests for GhostBrain correlation, cross-exam isolation, audit integrity, and deduplication."""

from __future__ import annotations

from backend.leak_intelligence.brain.audit import ReadOnlyAuditAdapter
from backend.leak_intelligence.brain.correlation import CorrelationEngine, EvidenceStrengthClass
from backend.leak_intelligence.brain.events import EventCategory, ProvenanceStatus, SecurityEvent


class _InvalidAuditLog:
    def append(self, event):
        raise NotImplementedError

    def verify_chain(self, exam_id: str) -> bool:
        return False


def _make_event(eid: str, exam_id: str, cat: EventCategory, *, prov: ProvenanceStatus = ProvenanceStatus.VERIFIED_INTERNAL, sha: str | None = None) -> SecurityEvent:
    return SecurityEvent(
        event_id=eid,
        exam_id=exam_id,
        category=cat,
        source_component="test-comp",
        source_event_id=eid,
        received_at="2026-12-10T12:00:00Z",
        provenance=prov,
        evidence_sha256=sha,
    )


def test_cross_exam_correlation_isolated_and_duplicates_deduped() -> None:
    eng = CorrelationEngine()
    events = [
        _make_event("EV-1", "EX-ALPHA01", EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED, sha="a" * 64),
        _make_event("EV-2", "EX-ALPHA01", EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED, sha="a" * 64),
        _make_event("EV-OTHER", "EX-BETA02", EventCategory.RELEASE_CONFIRMED),
    ]
    corr = eng.correlate("EX-ALPHA01", events)
    assert corr.individual_guilt_established is False
    # Duplicate camera event deduplicated to 1 signal
    cam_signals = [s for s in corr.signals if s.strength_class == EvidenceStrengthClass.CIRCUMSTANTIAL]
    assert len(cam_signals) == 1
    assert any("different exam_id" in c for c in corr.conflicting_findings)
    assert any("No verified RELEASE_CONFIRMED" in m for m in corr.missing_evidence)


def test_invalid_audit_chain_marked_untrusted() -> None:
    adapter = ReadOnlyAuditAdapter(audit_log=_InvalidAuditLog())
    status = adapter.verify_exam_audit("EX-ALPHA01")
    assert status.chain_status == "chain_invalid"
    assert status.events_trusted is False
    assert any("untrusted" in n for n in status.notes)


def test_simulated_release_confirmation_is_not_reported_as_m1_verified() -> None:
    event = _make_event(
        "EV-SIM-RELEASE",
        "EX-ALPHA01",
        EventCategory.RELEASE_CONFIRMED,
        prov=ProvenanceStatus.SIMULATED,
    )
    result = CorrelationEngine().correlate("EX-ALPHA01", [event])
    signal = next(item for item in result.signals if item.signal_id == "SIG-EV-SIM-RELEASE")
    assert signal.strength_class == EvidenceStrengthClass.UNVERIFIED_CLAIM
    assert "M1 verification is required" in signal.reason
    assert any("No verified RELEASE_CONFIRMED" in item for item in result.missing_evidence)
