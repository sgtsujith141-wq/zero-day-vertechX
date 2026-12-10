"""End-to-end synthetic Scenarios A, B, and C for GhostResponse."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.leak_intelligence.brain.events import CallerContext, EventCategory, ProvenanceStatus
from backend.leak_intelligence.brain.orchestrator import SyntheticExamDataProvider, make_ghostbrain
from backend.leak_intelligence.response import (
    ApprovalToken,
    ResponseActionState,
    SimulatedApprovalVerifier,
    SimulatedExecutionAdapter,
    make_ghostresponse,
)
from backend.leak_intelligence.response.actions import ActionTier
from backend.leak_intelligence.simulator import generate_synthetic_case, generate_synthetic_world
from backend.schemas.models import AbilitySpread, FairnessReport, LeakSourceClass, LeakSubmission


class _SimFairness:
    def verify(self, papers, bank, report_id: str) -> FairnessReport:
        return FairnessReport(
            report_id=report_id,
            exam_id=papers[0].exam_id,
            generated_at="2026-12-10T12:00:00Z",
            paper_ids=[p.paper_id for p in papers],
            spreads=[
                AbilitySpread(ability=-1.0, min_expected_score=20.0, max_expected_score=20.2, spread=0.2),
                AbilitySpread(ability=0.0, min_expected_score=45.0, max_expected_score=45.2, spread=0.2),
                AbilitySpread(ability=1.0, min_expected_score=70.0, max_expected_score=70.3, spread=0.3),
            ],
            max_setter_questions_in_any_paper=6,
            max_question_reuse=10,
            max_pairwise_overlap=25,
            mean_pairwise_overlap=10.0,
            all_constraints_satisfied=True,
            passed=True,
        )


class _SimAssignmentStateVerifier:
    def verify_assignment_state(self, exam_id, assignments) -> bool:
        return all(
            assignment.exam_id == exam_id and assignment.frozen
            for assignment in assignments
        )


def test_scenario_a_camera_plus_leak_response_survives_restart(tmp_path: Path) -> None:
    world = generate_synthetic_world(exam_id="EX-SCENA1", num_questions=450, num_centres=10, seed=101)
    case = generate_synthetic_case(world, "word_edits_10pct", leak_id="LK-SCENA1", seed=102)

    class _Provider(SyntheticExamDataProvider):
        def get_exam_data(self, exam_id: str):
            return world.bank, world.papers, world.assignments

    db_path = tmp_path / "scena.db"
    gb1 = make_ghostbrain(
        db_path=db_path, data_provider=_Provider(), evidence_dir=tmp_path / "ev", synthetic_mode=True
    )
    sim_exec = SimulatedExecutionAdapter()
    resp1 = make_ghostresponse(gb1, approval_verifier=SimulatedApprovalVerifier(), execution_adapter=sim_exec)

    sec_caller = CallerContext(
        caller_id="sim-sec",
        provenance=ProvenanceStatus.SIMULATED,
        authenticated=True,
        allowed_categories=frozenset(EventCategory),
    )
    inc_id = gb1.ingest_event(
        {
            "event_id": "EV-CAM-A",
            "exam_id": "EX-SCENA1",
            "category": EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED.value,
            "source_component": "sim-sec",
            "source_event_id": "CAM-A",
            "centre_id": world.assignments[0].centre_id,
        },
        sec_caller,
    )["incident_id"]
    gb1.submit_leak(case.submission, sec_caller, incident_id=inc_id)
    gb1.process_pending()

    plan = resp1.plan_for_incident(inc_id)
    assert plan.playbook_name == "camera_capable_device_detection"
    assert any("does not prove photography" in n for n in plan.notes)

    # Execute permitted low-risk actions via simulated adapter; high-impact stays APPROVAL_REQUIRED
    for act in plan.actions:
        out = resp1.execute_action(act.action_id, caller=sec_caller)
        if act.action_tier == ActionTier.LOW_RISK_AUTONOMOUS:
            assert out["state"] == ResponseActionState.SUCCEEDED.value
            assert out["execution_mode"] == "simulated"
            assert out["receipt"]["receipt_id"].startswith("SIM-RCPT-")
        elif act.action_tier == ActionTier.HIGH_IMPACT:
            assert out["state"] == ResponseActionState.APPROVAL_REQUIRED.value
            assert out["execution_mode"] == "unexecuted"

    gb1.storage.close()

    # Restart recovery
    gb2 = make_ghostbrain(
        db_path=db_path, data_provider=_Provider(), evidence_dir=tmp_path / "ev", synthetic_mode=True
    )
    resp2 = make_ghostresponse(gb2)
    persisted_actions = resp2.list_actions(incident_id=inc_id)
    assert len(persisted_actions) == len(plan.actions)
    assert any(a["state"] == ResponseActionState.SUCCEEDED.value for a in persisted_actions)
    assert any(
        entry["to_state"] == ResponseActionState.SUCCEEDED.value
        for action in persisted_actions
        for entry in action["history"]
    )
    gb2.storage.close()


def test_scenario_b_recovery_planner_evaluates_alternatives_without_mutating(tmp_path: Path) -> None:
    world = generate_synthetic_world(exam_id="EX-SCENB1", num_questions=450, num_centres=5, seed=201)
    case = generate_synthetic_case(world, "partial_leak", leak_id="LK-SCENB1", seed=202)
    assignments_snapshot = [a.model_dump() for a in world.assignments]

    class _Provider(SyntheticExamDataProvider):
        def get_exam_data(self, exam_id: str):
            return world.bank, world.papers, world.assignments

    gb = make_ghostbrain(
        db_path=tmp_path / "scenb.db",
        data_provider=_Provider(),
        evidence_dir=tmp_path / "ev",
        synthetic_mode=True,
    )
    resp = make_ghostresponse(
        gb,
        fairness_verifier=_SimFairness(),
        assignment_state_verifier=_SimAssignmentStateVerifier(),
    )

    caller = CallerContext(
        caller_id="sim-sec",
        provenance=ProvenanceStatus.SIMULATED,
        authenticated=True,
        allowed_categories=frozenset(EventCategory),
    )
    inc_id = gb.submit_leak(case.submission, caller)["incident_id"]
    gb.process_pending()

    rec_plan = resp.plan_recovery(inc_id)
    assert rec_plan.overall_status in ("APPROVAL_REQUIRED", "REVIEW_REQUIRED")
    assert len(rec_plan.centre_plans) >= 1
    assert rec_plan.centre_plans[0].status == "APPROVAL_REQUIRED"
    assert len(rec_plan.centre_plans[0].alternatives) == 2
    assert [a.model_dump() for a in world.assignments] == assignments_snapshot
    gb.storage.close()


def test_scenario_c_fabricated_leak_and_forged_auth_no_harmful_execution(tmp_path: Path) -> None:
    world = generate_synthetic_world(exam_id="EX-SCENC1", num_questions=450, num_centres=5, seed=301)
    case = generate_synthetic_case(world, "fabricated_leak", leak_id="LK-SCENC1", seed=302)

    class _Provider(SyntheticExamDataProvider):
        def get_exam_data(self, exam_id: str):
            return world.bank, world.papers, world.assignments

    gb = make_ghostbrain(
        db_path=tmp_path / "scenc.db",
        data_provider=_Provider(),
        evidence_dir=tmp_path / "ev",
        synthetic_mode=True,
    )
    sim_exec = SimulatedExecutionAdapter()
    resp = make_ghostresponse(gb, approval_verifier=SimulatedApprovalVerifier(), execution_adapter=sim_exec)

    anon = CallerContext(
        caller_id="anon-portal",
        provenance=ProvenanceStatus.UNVERIFIED_EXTERNAL,
        authenticated=False,
        allowed_categories=frozenset({EventCategory.SUSPECTED_LEAK_RECEIVED}),
    )
    inc_id = gb.submit_leak(case.submission, anon)["incident_id"]
    gb.process_pending()

    assessments = gb.get_assessment(inc_id)
    assert assessments[-1]["leak_report"]["source_class"] == LeakSourceClass.FABRICATED.value

    plan = resp.plan_for_incident(inc_id)
    assert plan.playbook_name == "fabricated_or_insufficient_evidence_leak"
    for act in plan.actions:
        with pytest.raises(PermissionError, match="cannot inspect or reconcile"):
            resp.execute_action(act.action_id, caller=anon)
        assert resp.get_action(act.action_id)["state"] == ResponseActionState.PROPOSED.value

    assert sim_exec.executed_actions == []
    gb.storage.close()
