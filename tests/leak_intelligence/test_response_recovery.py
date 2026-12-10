"""Tests for GhostResponse exposure-driven recovery planner."""

from __future__ import annotations

from backend.leak_intelligence.response.recovery import RecoveryPlanner
from backend.leak_intelligence.simulator import generate_synthetic_world
from backend.schemas.models import AbilitySpread, FairnessReport


class _PassingFairnessVerifier:
    def verify(self, papers, bank, report_id: str) -> FairnessReport:
        return FairnessReport(
            report_id=report_id,
            exam_id=papers[0].exam_id,
            generated_at="2026-12-10T12:00:00Z",
            paper_ids=[p.paper_id for p in papers],
            spreads=[
                AbilitySpread(ability=-1.0, min_expected_score=20.0, max_expected_score=20.3, spread=0.3),
                AbilitySpread(ability=0.0, min_expected_score=45.0, max_expected_score=45.2, spread=0.2),
                AbilitySpread(ability=1.0, min_expected_score=70.0, max_expected_score=70.4, spread=0.4),
            ],
            max_setter_questions_in_any_paper=6,
            max_question_reuse=10,
            max_pairwise_overlap=25,
            mean_pairwise_overlap=10.0,
            all_constraints_satisfied=True,
            passed=True,
        )


class _PassingAssignmentStateVerifier:
    def verify_assignment_state(self, exam_id, assignments) -> bool:
        return all(
            assignment.exam_id == exam_id and assignment.frozen
            for assignment in assignments
        )


class _ExpectedAssignmentStateVerifier:
    def __init__(self, expected_assignments) -> None:
        self.expected_assignments = tuple(expected_assignments)

    def verify_assignment_state(self, exam_id, assignments) -> bool:
        return (
            tuple(assignments) == self.expected_assignments
            and all(assignment.exam_id == exam_id and assignment.frozen for assignment in assignments)
        )


class _FailingFairnessVerifier:
    def verify(self, papers, bank, report_id: str) -> FairnessReport:
        return FairnessReport(
            report_id=report_id,
            exam_id=papers[0].exam_id,
            generated_at="2026-12-10T12:00:00Z",
            paper_ids=[p.paper_id for p in papers],
            spreads=[
                AbilitySpread(ability=-1.0, min_expected_score=20.0, max_expected_score=21.0, spread=1.0),
                AbilitySpread(ability=0.0, min_expected_score=45.0, max_expected_score=45.2, spread=0.2),
                AbilitySpread(ability=1.0, min_expected_score=70.0, max_expected_score=70.4, spread=0.4),
            ],
            max_setter_questions_in_any_paper=6,
            max_question_reuse=10,
            max_pairwise_overlap=25,
            mean_pairwise_overlap=10.0,
            all_constraints_satisfied=True,
            passed=False,
        )


class _RejectCombinedFairnessVerifier:
    def __init__(self, base_paper_ids: set[str]) -> None:
        self.base_paper_ids = base_paper_ids
        self.replacement_counts: list[int] = []

    def verify(self, papers, bank, report_id: str) -> FairnessReport:
        replacement_count = sum(p.paper_id not in self.base_paper_ids for p in papers)
        self.replacement_counts.append(replacement_count)
        passed = replacement_count <= 1
        return FairnessReport(
            report_id=report_id,
            exam_id=papers[0].exam_id,
            generated_at="2026-12-10T12:00:00Z",
            paper_ids=[p.paper_id for p in papers],
            spreads=[
                AbilitySpread(
                    ability=-1.0,
                    min_expected_score=20.0,
                    max_expected_score=20.2 if passed else 21.0,
                    spread=0.2 if passed else 1.0,
                ),
                AbilitySpread(ability=0.0, min_expected_score=45.0, max_expected_score=45.2, spread=0.2),
                AbilitySpread(ability=1.0, min_expected_score=70.0, max_expected_score=70.4, spread=0.4),
            ],
            max_setter_questions_in_any_paper=6,
            max_question_reuse=10,
            max_pairwise_overlap=25,
            mean_pairwise_overlap=10.0,
            all_constraints_satisfied=passed,
            passed=passed,
        )


def test_recovery_planner_unavailable_and_failed_fairness_and_offline_blocked() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=5, seed=91)
    a0 = world.assignments[0]
    sel_paper = next(p for p in world.papers if p.paper_id == a0.selected_paper_id)
    leaked_qids = set(sel_paper.question_ids[:30])

    # 1. Unavailable FairnessVerifier -> REVIEW_REQUIRED / BLOCKED
    p_unavail = RecoveryPlanner(fairness_verifier=None).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=leaked_qids,
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=[a0],
    )
    assert p_unavail.overall_status in ("REVIEW_REQUIRED", "BLOCKED")
    assert p_unavail.centre_plans[0].recommended_paper_id is None

    # 2. Failing FairnessVerifier (spread > 0.5) -> BLOCKED
    p_fail = RecoveryPlanner(
        fairness_verifier=_FailingFairnessVerifier(),
        assignment_state_verifier=_PassingAssignmentStateVerifier(),
    ).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=leaked_qids,
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=[a0],
    )
    assert p_fail.overall_status == "BLOCKED"
    assert p_fail.centre_plans[0].status == "BLOCKED"

    # 3. Offline redistribution unavailable -> BLOCKED
    p_offline = RecoveryPlanner(
        fairness_verifier=_PassingFairnessVerifier(),
        assignment_state_verifier=_PassingAssignmentStateVerifier(),
    ).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=leaked_qids,
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=[a0],
        offline_redistribution_available=False,
        offline_centre_ids={a0.centre_id},
    )
    assert p_offline.overall_status == "BLOCKED"
    assert p_offline.centre_plans[0].status == "BLOCKED"

    # 4. Passing fairness + online redistribution -> APPROVAL_REQUIRED, assignments untouched
    before = a0.model_dump()
    p_ok = RecoveryPlanner(
        fairness_verifier=_PassingFairnessVerifier(),
        assignment_state_verifier=_PassingAssignmentStateVerifier(),
    ).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=leaked_qids,
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=[a0],
    )
    assert p_ok.overall_status == "APPROVAL_REQUIRED"
    assert p_ok.centre_plans[0].recommended_paper_id in a0.candidate_paper_ids
    assert p_ok.centre_plans[0].recommended_paper_id != a0.selected_paper_id
    assert a0.model_dump() == before


def test_combined_recovery_recommendations_require_global_fairness() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=5, seed=92)
    exposed_assignments = world.assignments[:2]
    matched_qids = {
        qid
        for assignment in exposed_assignments
        for qid in next(p for p in world.papers if p.paper_id == assignment.selected_paper_id).question_ids
    }
    base_paper_ids = {a.selected_paper_id for a in world.assignments}
    verifier = _RejectCombinedFairnessVerifier(base_paper_ids)

    report = RecoveryPlanner(
        fairness_verifier=verifier,
        assignment_state_verifier=_PassingAssignmentStateVerifier(),
    ).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=matched_qids,
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=world.assignments,
    )

    assert len(report.centre_plans) >= 2
    assert all(plan.recommended_paper_id is None for plan in report.centre_plans)
    assert all(plan.status == "REVIEW_REQUIRED" for plan in report.centre_plans)
    assert report.overall_status == "REVIEW_REQUIRED"
    assert max(verifier.replacement_counts) > 1


def test_recovery_requires_frozen_assignment_state() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=5, seed=93)
    assignment = world.assignments[0].model_copy(update={"frozen": False})
    selected_paper = next(p for p in world.papers if p.paper_id == assignment.selected_paper_id)

    report = RecoveryPlanner(
        fairness_verifier=_PassingFairnessVerifier(),
        assignment_state_verifier=_PassingAssignmentStateVerifier(),
    ).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=set(selected_paper.question_ids),
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=[assignment],
    )

    assert report.centre_plans[0].recommended_paper_id is None
    assert report.centre_plans[0].status == "BLOCKED"


def test_recovery_requires_trusted_assignment_verification_and_complete_set() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=5, seed=94)
    assignment = world.assignments[0]
    selected_paper = next(p for p in world.papers if p.paper_id == assignment.selected_paper_id)

    report = RecoveryPlanner(fairness_verifier=_PassingFairnessVerifier()).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=set(selected_paper.question_ids),
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=[assignment],
    )

    assert report.centre_plans[0].recommended_paper_id is None
    assert report.centre_plans[0].alternatives
    assert all(not alternative.assignment_state_verified for alternative in report.centre_plans[0].alternatives)
    assert any("no alternative paper can be recommended" in item for item in report.limitations)


def test_recovery_rejects_partial_global_assignment_set() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=5, seed=95)
    assignment = world.assignments[0]
    selected_paper = next(p for p in world.papers if p.paper_id == assignment.selected_paper_id)

    report = RecoveryPlanner(
        fairness_verifier=_PassingFairnessVerifier(),
        assignment_state_verifier=_ExpectedAssignmentStateVerifier(world.assignments),
    ).plan_recovery(
        exam_id=world.exam_id,
        matched_question_ids=set(selected_paper.question_ids),
        ambiguous_question_ids=set(),
        bank=world.bank,
        papers=world.papers,
        assignments=[assignment],
    )

    assert report.centre_plans[0].recommended_paper_id is None
    assert all(
        not alternative.assignment_state_verified
        for alternative in report.centre_plans[0].alternatives
    )
