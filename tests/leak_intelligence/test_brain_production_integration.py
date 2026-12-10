"""Production GhostBrain contracts against M1's real forensic stores and readers."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.forensics.integration import (
    GHOSTBRAIN,
    ForensicAccessDenied,
    build_forensic_context,
    load_ghostbrain,
)
from backend.forensics.vault import Actor, EvidenceForbidden, EvidenceInvalid, EvidenceNotFound
from backend.leak_intelligence.brain.events import CallerContext, EventCategory, ProvenanceStatus
from backend.leak_intelligence.brain.orchestrator import (
    ProductionGhostBrainIntegrationPending,
    SyntheticExamDataProvider,
    make_ghostbrain,
)
from backend.leak_intelligence.response import make_ghostresponse
from backend.schemas.models import LeakSubmission
from tests.forensics.helpers import central_api, local_app
from tests.harness import EXAM, build, to_state


def _environment(tmp_path, state: str = "RELEASE_READY"):
    env = to_state(build(tmp_path, 6, 2), state)
    if state == "RELEASE_READY":
        env.after_T()
        env.system.release_online(EXAM, "C001")
    context = build_forensic_context(env.system)
    actor = Actor("investigator", "test-investigator")
    if state == "RELEASE_READY":
        inputs = context.forensic_inputs(EXAM, actor)
        question_map = {question.content.question_id: question for question in inputs.bank}
        items = [question_map[qid].content.stem for qid in inputs.papers[0].question_ids[:20]]
    else:
        items = [f"synthetic question {index}" for index in range(20)]
    submission = LeakSubmission(
        leak_id="LK-PROD-01",
        exam_id=EXAM,
        received_at="2027-03-01T10:00:00Z",
        items=items,
    )
    evidence = context.vault.store(
        EXAM,
        json.dumps(submission.model_dump(mode="json"), sort_keys=True).encode("utf-8"),
        actor,
        original_name="leak-submission.json",
    )
    caller = CallerContext(
        caller_id="investigator-api",
        provenance=ProvenanceStatus.UNVERIFIED_EXTERNAL,
        authenticated=False,
        allowed_categories=frozenset({EventCategory.SUSPECTED_LEAK_RECEIVED}),
    )
    return env, context, actor, submission, evidence, caller


def test_context_factory_uses_m1_providers_and_rejects_synthetic_substitution(tmp_path) -> None:
    env, context, _, _, _, _ = _environment(tmp_path)
    service = load_ghostbrain(context)
    assert service is not None
    assert not hasattr(service, "storage")
    assert service.data_provider.matches_context(context)
    assert not hasattr(service.evidence, "retrieve")
    with pytest.raises(ProductionGhostBrainIntegrationPending, match="context-bound"):
        make_ghostbrain(context=context, data_provider=SyntheticExamDataProvider())
    with pytest.raises(ProductionGhostBrainIntegrationPending, match="requires an M1 ForensicContext"):
        make_ghostbrain()
    with pytest.raises(ProductionGhostBrainIntegrationPending, match="not integrated"):
        make_ghostresponse(service)
    env.system.conn.close()


def test_production_analysis_persists_idempotently_through_m1_after_service_restart(tmp_path) -> None:
    env, context, actor, submission, evidence, caller = _environment(tmp_path)
    assignments_before = [
        item.model_dump(mode="json")
        for item in context.forensic_inputs(EXAM, actor).assignments
    ]
    first_service = make_ghostbrain(context=context)
    first = first_service.analyze_leak(
        submission,
        source_evidence_id=evidence.evidence_id,
        caller=caller,
        actor=actor,
    )
    assert first.status == "accepted"
    assert first.report is not None
    assert first.report.exam_id == EXAM
    assert first.ranked_hypotheses
    assert all(
        hypothesis["score_kind"] == "heuristic_score"  # schema v1.2.0 ScoreKind value (D046)
        and hypothesis["calibration_status"] == "uncalibrated"
        and "posterior" not in hypothesis and "credible_interval" not in hypothesis
        and hypothesis["individual_guilt_established"] is False
        for hypothesis in first.ranked_hypotheses
    )
    assert first.risk_assessment["individual_guilt_established"] is False
    assert first.audit_verification["input_snapshot_sha256"]
    assert first.audit_verification["release_snapshot_sha256"]
    assert first.audit_verification["signature_statuses"]
    assert first.audit_verification["anchor_statuses"]
    assert first.audit_verification["synchronization_statuses"]
    assert first.audit_verification["release_statuses"]
    assert first.risk_assessment["disclosure_timing"] == "unknown"
    assert any("No verified RELEASE_CONFIRMED" in item for item in first.correlation["missing_evidence"])
    assert any("token issuance alone" in item for item in first.report.limitations)

    first_incident = context.incidents.get(EXAM, first.incident_id, actor)
    assert any(entry["entry_type"] == "recommendation" for entry in first_incident["entries"])
    assert all(
        entry["body"].get("executed") is False
        for entry in first_incident["entries"]
        if entry["entry_type"] == "recommendation"
    )
    assert any(item.kind == "derived:artifact" for item in context.evidence.list(EXAM))
    assert [
        item.model_dump(mode="json")
        for item in context.forensic_inputs(EXAM, actor).assignments
    ] == assignments_before
    assert not hasattr(first_service, "execute_action")

    # A fresh context and service use the same M1 SQLite/vault state, not GhostBrainStorage.
    restarted_context = build_forensic_context(env.system)
    restarted_service = make_ghostbrain(context=restarted_context)
    prior_entry_count = len(
        restarted_context.incidents.get(EXAM, first.incident_id, actor)["entries"]
    )
    prior_derived_count = sum(
        record.kind == "derived:artifact"
        for record in restarted_context.evidence.list(EXAM)
    )
    replay = restarted_service.analyze_leak(
        submission,
        source_evidence_id=evidence.evidence_id,
        caller=caller,
        actor=actor,
    )
    assert replay.status == "replayed"
    assert replay.report is None
    assert replay.bundle_evidence_id == first.bundle_evidence_id
    assert len(restarted_context.incidents.get(EXAM, first.incident_id, actor)["entries"]) == prior_entry_count
    assert sum(
        record.kind == "derived:artifact"
        for record in restarted_context.evidence.list(EXAM)
    ) == prior_derived_count
    changed_service = make_ghostbrain(context=build_forensic_context(env.system))
    with pytest.raises(EvidenceInvalid, match="different submission content"):
        changed_service.analyze_leak(
            submission.model_copy(update={"source_description": "different submitted content"}),
            source_evidence_id=evidence.evidence_id,
            caller=caller,
            actor=actor,
        )
    env.system.conn.close()


def test_only_m1_verified_decryption_sets_post_release_timing(tmp_path) -> None:
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.system.release_online(EXAM, "C001")
    app = central_api(env)
    with TestClient(app) as central:
        with local_app(env, "C002", central_client=central, sync_interval_s=0) as client:
            assert client.post("/local/v1/release/online").status_code == 200
            assert client.post("/local/v1/sync").json()["status"] == "ok"
        context = build_forensic_context(app.state.system)
        actor = Actor("investigator", "test-investigator")
        inputs = context.forensic_inputs(EXAM, actor)
        question_map = {question.content.question_id: question for question in inputs.bank}
        submission = LeakSubmission(
            leak_id="LK-CONFIRMED",
            exam_id=EXAM,
            received_at="2027-03-01T10:00:00Z",
            items=[question_map[qid].content.stem for qid in inputs.papers[0].question_ids[:20]],
        )
        evidence = context.vault.store(
            EXAM,
            json.dumps(submission.model_dump(mode="json"), sort_keys=True).encode("utf-8"),
            actor,
            original_name="confirmed-leak.json",
        )
        caller = CallerContext(
            caller_id="investigator-api",
            provenance=ProvenanceStatus.UNVERIFIED_EXTERNAL,
            authenticated=False,
            allowed_categories=frozenset({EventCategory.SUSPECTED_LEAK_RECEIVED}),
        )
        result = make_ghostbrain(context=context).analyze_leak(
            submission,
            source_evidence_id=evidence.evidence_id,
            caller=caller,
            actor=actor,
        )
        assert result.risk_assessment["disclosure_timing"] == "post_release"
        assert any("C002:confirmed:full:verified:verified" in item
                   for item in result.audit_verification["release_statuses"])
        assert any("M1-verified release_confirmed" in signal["reason"]
                   for signal in result.correlation["signals"])
    env.system.conn.close()


def test_pre_release_and_non_investigator_content_access_fail_closed(tmp_path) -> None:
    env, context, actor, submission, evidence, caller = _environment(tmp_path, state="FROZEN")
    service = make_ghostbrain(context=context)
    with pytest.raises(ForensicAccessDenied):
        service.analyze_leak(
            submission,
            source_evidence_id=evidence.evidence_id,
            caller=caller,
            actor=actor,
        )
    with pytest.raises(EvidenceForbidden, match="investigator-scoped"):
        service.data_provider.get_forensic_inputs(EXAM, actor=Actor("admin", "admin-1"))
    assert context.incidents.list(EXAM, GHOSTBRAIN) == []
    env.system.conn.close()


def test_cross_exam_incident_association_is_rejected(tmp_path) -> None:
    env, context, actor, _, _, _ = _environment(tmp_path)
    env.system.create_exam("EX-OTHER", "2027-03-02T09:00:00Z", synthetic=True)
    service = make_ghostbrain(context=context)
    caller_id = "tip-portal"
    incident_id = service.create_incident(
        EXAM,
        dedup_key="cross-exam-test",
        summary="Cross exam isolation check",
        actor=actor,
    )["incident_id"]
    with pytest.raises(EvidenceNotFound):
        service.submit_event(
            {
                "event_id": "EV-CROSS-EXAM",
                "exam_id": "EX-OTHER",
                "incident_id": incident_id,
                "category": EventCategory.ANONYMOUS_TIP_RECEIVED.value,
                "source_component": caller_id,
                "source_event_id": "TIP-CROSS-EXAM",
            },
            caller=CallerContext(
                caller_id=caller_id,
                provenance=ProvenanceStatus.UNVERIFIED_EXTERNAL,
                authenticated=False,
                allowed_categories=frozenset({EventCategory.ANONYMOUS_TIP_RECEIVED}),
            ),
            actor=actor,
        )
    assert context.incidents.get(EXAM, incident_id, actor)["exam_id"] == EXAM
    env.system.conn.close()


def test_audit_verification_projection_is_bounded_at_exam_scale():
    """D048: per-event audit statuses for a 500-centre exam exceeded M1's 64 KiB incident-entry limit."""
    import json

    from backend.forensics.incidents import MAX_BODY
    from backend.leak_intelligence.brain.production import ForensicAuditVerificationStatus

    events = tuple(f"EVT-{i:06d}:verified" for i in range(6000)) + ("EVT-BAD:invalid",)
    sigs = tuple(f"EVT-{i:06d}:verified" for i in range(6000)) + ("EVT-BAD:invalid_or_unavailable",)
    rel = tuple(f"C{i:03d}:confirmed:bound:verified" for i in range(500))
    st = ForensicAuditVerificationStatus(chain_status="chain_verified", checkpoint_status="checkpoint_verified",
                                         events_trusted=True, notes=("n",) * 100, snapshot_sha256="a" * 64,
                                         event_statuses=events, signature_statuses=sigs, release_statuses=rel,
                                         chain_statuses=("verified",), anchor_statuses=("anchored",))
    d = st.to_bounded_dict()
    assert len(json.dumps(d)) < MAX_BODY // 4
    assert d["event_statuses"]["total"] == 6001 and d["event_statuses"]["by_status"]["invalid"] == 1
    assert d["event_statuses"]["not_verified_sample"] == ["EVT-BAD:invalid"]      # failures are never dropped
    assert d["signature_statuses"]["by_status"]["invalid_or_unavailable"] == 1
    assert d["release_statuses"]["by_status"] == {"confirmed:bound:verified": 500}
    assert d["snapshot_sha256"] == "a" * 64 and d["chain_statuses"] == ["verified"]  # states kept separate


# --- from M3 425fbc0
def test_direct_production_constructor_rejects_synthetic_and_forged_dependencies(tmp_path):
    """9.1: constructing ProductionGhostBrainService directly must not bypass make_ghostbrain's safeguards."""
    from types import SimpleNamespace

    from backend.leak_intelligence.brain.orchestrator import (
        LocalSyntheticEvidenceStore,
        SyntheticExamDataProvider,
    )
    from backend.leak_intelligence.brain.production import (
        ForensicContextExamDataProvider,
        ProductionGhostBrainIntegrationError,
        ProductionGhostBrainService,
    )

    env = build(tmp_path, n_centres=3, n_offline=1)
    context = build_forensic_context(env.system)

    forged_context = SimpleNamespace(incidents=context.incidents, vault=context.vault)
    with pytest.raises(ProductionGhostBrainIntegrationError, match="ForensicContext"):
        ProductionGhostBrainService(forged_context)  # duck-typed context

    class LookalikeProvider(SyntheticExamDataProvider):
        def matches_context(self, _ctx):  # claims to be bound to the context
            return True

    for kwargs in (
        {"data_provider": SyntheticExamDataProvider()},
        {"data_provider": LookalikeProvider()},
        {"evidence_store": LocalSyntheticEvidenceStore(tmp_path / "ev")},
        {"audit_adapter": SimpleNamespace(matches_context=lambda _c: True)},
    ):
        with pytest.raises(ProductionGhostBrainIntegrationError, match="Production requires"):
            ProductionGhostBrainService(context, **kwargs)

    with pytest.raises(ProductionGhostBrainIntegrationPending):
        make_ghostbrain()  # no context and synthetic not explicitly enabled -> fail closed
    with pytest.raises(ProductionGhostBrainIntegrationPending):
        make_ghostbrain(context=context, synthetic_mode=True)
    with pytest.raises(ProductionGhostBrainIntegrationPending):
        make_ghostbrain(context=context, data_provider=SyntheticExamDataProvider())

    service = ProductionGhostBrainService(context, data_provider=ForensicContextExamDataProvider(context))
    assert type(service.data_provider) is ForensicContextExamDataProvider  # genuine bound adapter accepted
