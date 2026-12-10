"""Tests for GhostBrain internal event model, gateway security, and AuditEvent adapter."""

from __future__ import annotations

import pytest

from backend.leak_intelligence.brain.events import (
    CallerContext,
    EventCategory,
    ProvenanceStatus,
    from_audit_event,
)
from backend.leak_intelligence.brain.gateway import (
    EXTERNAL_ALLOWED_CATEGORIES,
    EventConflictError,
    EventFloodError,
    EventGateway,
    EventGatewayError,
    GatewayConfig,
    QueueBackpressureError,
    UnauthorizedSourceError,
)
from backend.schemas.models import AuditAction, AuditEvent


def _internal_caller() -> CallerContext:
    return CallerContext(
        caller_id="centre-security-daemon",
        provenance=ProvenanceStatus.VERIFIED_INTERNAL,
        authenticated=True,
        allowed_categories=frozenset(EventCategory),
    )


def _external_caller() -> CallerContext:
    return CallerContext(
        caller_id="anon-tip-portal",
        provenance=ProvenanceStatus.UNVERIFIED_EXTERNAL,
        authenticated=False,
        allowed_categories=EXTERNAL_ALLOWED_CATEGORIES,
    )


def test_valid_event_ingestion_and_replay() -> None:
    gw = EventGateway()
    raw = {
        "event_id": "EV-001",
        "exam_id": "EX-DEMO2026",
        "category": EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED.value,
        "source_component": "centre-monitor",
        "source_event_id": "CAM-142-1",
        "centre_id": "C142",
        "payload": {"device_type": "simulated_camera"},
    }
    res1 = gw.ingest(raw, _internal_caller())
    assert res1.status == "accepted"
    assert res1.event.provenance == ProvenanceStatus.VERIFIED_INTERNAL

    res2 = gw.ingest(raw, _internal_caller())
    assert res2.status == "replayed"


def test_forged_trusted_event_and_unauthorized_source_rejected() -> None:
    gw = EventGateway()
    forged = {
        "event_id": "EV-FORGE",
        "exam_id": "EX-DEMO2026",
        "category": EventCategory.RELEASE_CONFIRMED.value,
        "source_component": "anon",
        "source_event_id": "F-1",
        "provenance": "verified_internal",
    }
    with pytest.raises(UnauthorizedSourceError):
        gw.ingest(forged, _external_caller())

    ext_internal_cat = {
        "event_id": "EV-EXT-INT",
        "exam_id": "EX-DEMO2026",
        "category": EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED.value,
        "source_component": "anon",
        "source_event_id": "F-2",
    }
    with pytest.raises(UnauthorizedSourceError):
        gw.ingest(ext_internal_cat, _external_caller())


def test_conflicting_event_id_reuse_and_malformed_rejected() -> None:
    gw = EventGateway()
    raw1 = {
        "event_id": "EV-DUP",
        "exam_id": "EX-DEMO2026",
        "category": EventCategory.ANONYMOUS_TIP_RECEIVED.value,
        "source_component": "tip-box",
        "source_event_id": "T-1",
        "payload": {"note": "first"},
    }
    raw2 = {**raw1, "payload": {"note": "tampered"}}
    gw.ingest(raw1, _external_caller())
    with pytest.raises(EventConflictError):
        gw.ingest(raw2, _external_caller())

    with pytest.raises(EventGatewayError, match="Unsupported event category"):
        gw.ingest({**raw1, "event_id": "EV-BADCAT", "category": "bogus_cat"}, _external_caller())


def test_queue_backpressure_and_event_flood_protection() -> None:
    gw = EventGateway(config=GatewayConfig(max_queue_depth=2, max_events_per_exam=2))
    base = {
        "exam_id": "EX-DEMO2026",
        "category": EventCategory.ANONYMOUS_TIP_RECEIVED.value,
        "source_component": "tip-box",
    }
    with pytest.raises(QueueBackpressureError):
        gw.ingest({**base, "event_id": "EV-Q", "source_event_id": "Q1"}, _external_caller(), current_queue_depth=2)

    gw.ingest({**base, "event_id": "EV-1", "source_event_id": "S1"}, _external_caller())
    gw.ingest({**base, "event_id": "EV-2", "source_event_id": "S2"}, _external_caller())
    with pytest.raises(EventFloodError):
        gw.ingest({**base, "event_id": "EV-3", "source_event_id": "S3"}, _external_caller())


def test_audit_event_adapter() -> None:
    ae = AuditEvent(
        event_id="AE-1",
        sequence=1,
        timestamp="2026-12-10T10:00:00Z",
        exam_id="EX-DEMO2026",
        actor_type="central",
        actor_id="central-1",
        action=AuditAction.RELEASE_ONLINE,
        subject_ids=["C001"],
        payload_sha256="a" * 64,
        prev_event_sha256="0" * 64,
        event_sha256="b" * 64,
    )
    se = from_audit_event(ae)
    assert se.category == EventCategory.RELEASE_TOKEN_ISSUED
    assert se.provenance == ProvenanceStatus.VERIFIED_INTERNAL

    decryption = from_audit_event(
        ae.model_copy(
            update={
                "event_id": "AE-2",
                "action": AuditAction.PACKAGE_DECRYPTED,
            }
        )
    )
    assert decryption.category == EventCategory.DECRYPTION_UNCONFIRMED
    assert decryption.category != EventCategory.RELEASE_CONFIRMED
