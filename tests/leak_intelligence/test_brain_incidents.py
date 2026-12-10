"""Tests for GhostBrain incident state machine, SQLite persistence, restart recovery, and concurrency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from backend.leak_intelligence.brain.events import CallerContext, EventCategory, ProvenanceStatus
from backend.leak_intelligence.brain.incidents import (
    IncidentManager,
    IncidentState,
    InvalidStateTransitionError,
)
from backend.leak_intelligence.brain.orchestrator import make_ghostbrain
from backend.leak_intelligence.brain.storage import GhostBrainStorage


def test_invalid_state_transition_rejected() -> None:
    storage = GhostBrainStorage(":memory:")
    mgr = IncidentManager(storage)
    mgr.create_incident("INC-1", "EX-DEMO2026")
    with pytest.raises(InvalidStateTransitionError):
        mgr.transition("INC-1", IncidentState.RESOLVED, reason="skip_validation")


def test_persistence_and_restart_recovery(tmp_path: Path) -> None:
    db_file = tmp_path / "ghostbrain.db"
    caller = CallerContext(
        caller_id="sim-monitor",
        provenance=ProvenanceStatus.SIMULATED,
        authenticated=True,
        allowed_categories=frozenset(EventCategory),
    )

    gb1 = make_ghostbrain(db_path=db_file, evidence_dir=tmp_path / "ev", synthetic_mode=True)
    res = gb1.ingest_event(
        {
            "event_id": "EV-REC-1",
            "exam_id": "EX-DEMO2026",
            "category": EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED.value,
            "source_component": "sim-monitor",
            "source_event_id": "CAM-1",
            "centre_id": "C001",
        },
        caller,
    )
    inc_id = res["incident_id"]
    gb1.storage.close()

    # Simulate service restart with a fresh orchestrator instance on same SQLite DB
    gb2 = make_ghostbrain(db_path=db_file, evidence_dir=tmp_path / "ev", synthetic_mode=True)
    proc = gb2.process_pending()
    assert proc["processed"] == 1
    inc = gb2.get_incident(inc_id)
    assert inc is not None
    assert inc["state"] == IncidentState.ASSESSED.value
    assert len(gb2.get_assessment(inc_id)) == 1
    gb2.storage.close()


def test_concurrent_duplicate_processing_safe(tmp_path: Path) -> None:
    db_file = tmp_path / "conc.db"
    gb = make_ghostbrain(db_path=db_file, evidence_dir=tmp_path / "ev", synthetic_mode=True)
    caller = CallerContext(
        caller_id="sim-monitor",
        provenance=ProvenanceStatus.VERIFIED_INTERNAL,
        authenticated=True,
        allowed_categories=frozenset(EventCategory),
    )
    raw = {
        "event_id": "EV-CONC-1",
        "exam_id": "EX-DEMO2026",
        "category": EventCategory.AUTHORIZATION_FAILURE.value,
        "source_component": "sim-monitor",
        "source_event_id": "AUTH-1",
        "centre_id": "C001",
    }

    def worker() -> str:
        return gb.ingest_event(raw, caller)["status"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(lambda _: worker(), range(4)))

    assert statuses.count("accepted") == 1
    assert statuses.count("replayed") == 3
    gb.storage.close()


def test_investigation_failure_isolated_without_crashing_other_incidents(tmp_path: Path) -> None:
    class _FlakyProvider:
        def get_exam_data(self, exam_id: str):
            if exam_id == "EX-FAIL01":
                raise RuntimeError("Simulated provider outage")
            from backend.leak_intelligence.brain.orchestrator import SyntheticExamDataProvider
            return SyntheticExamDataProvider().get_exam_data(exam_id)

    gb = make_ghostbrain(
        db_path=tmp_path / "iso.db",
        data_provider=_FlakyProvider(),
        evidence_dir=tmp_path / "ev",
        synthetic_mode=True,
    )
    caller = CallerContext(
        caller_id="sim",
        provenance=ProvenanceStatus.SIMULATED,
        authenticated=True,
        allowed_categories=frozenset(EventCategory),
    )
    from backend.schemas.models import LeakSubmission

    gb.submit_leak(
        LeakSubmission(
            leak_id="LK-FAIL1",
            exam_id="EX-FAIL01",
            received_at="2026-12-10T12:00:00Z",
            items=["item"] * 20,
        ),
        caller,
    )
    gb.ingest_event(
        {
            "event_id": "EV-OK1",
            "exam_id": "EX-OK01",
            "category": EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED.value,
            "source_component": "sim",
            "source_event_id": "OK-1",
            "centre_id": "C001",
        },
        caller,
    )
    res = gb.process_pending()
    assert res["failed"] == 1
    assert res["processed"] == 1
    gb.storage.close()
