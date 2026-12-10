"""Read-only exposure-driven alternative paper recovery planner."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Protocol, Sequence

from backend.core.interfaces import FairnessVerifier
from backend.schemas.common import MAX_EXPECTED_SCORE_SPREAD
from backend.schemas.models import CentreAssignment, Paper, Question


@dataclass(frozen=True)
class AlternativePaperEval:
    paper_id: str
    leaked_overlap_count: int
    ambiguous_overlap_count: int
    composition_valid: bool
    global_fairness_status: str  # "passed" | "failed" | "unavailable"
    assignment_state_verified: bool
    max_fairness_spread: float | None
    viable: bool
    reason: str


@dataclass(frozen=True)
class CentreRecoveryPlan:
    centre_id: str
    current_selected_paper_id: str
    current_exposure_count: int
    recommended_paper_id: str | None
    status: str  # "APPROVAL_REQUIRED" | "BLOCKED" | "REVIEW_REQUIRED"
    alternatives: tuple[AlternativePaperEval, ...]
    requires_m1_recommitment: bool
    notes: tuple[str, ...]


@dataclass(frozen=True)
class RecoveryPlanReport:
    exam_id: str
    overall_status: str  # "APPROVAL_REQUIRED" | "BLOCKED" | "REVIEW_REQUIRED"
    exam_started: bool
    redistribution_available: bool
    centre_plans: tuple[CentreRecoveryPlan, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AssignmentStateVerifier(Protocol):
    """Trusted adapter that verifies the complete frozen assignment state."""

    def verify_assignment_state(
        self, exam_id: str, assignments: Sequence[CentreAssignment]
    ) -> bool:
        ...


class RecoveryPlanner:
    """Evaluates candidate alternative papers without mutating assignments."""

    def __init__(
        self,
        fairness_verifier: FairnessVerifier | None = None,
        assignment_state_verifier: AssignmentStateVerifier | None = None,
    ) -> None:
        self.fairness_verifier = fairness_verifier
        self.assignment_state_verifier = assignment_state_verifier

    def plan_recovery(
        self,
        *,
        exam_id: str,
        matched_question_ids: set[str],
        ambiguous_question_ids: set[str],
        bank: Sequence[Question],
        papers: Sequence[Paper],
        assignments: Sequence[CentreAssignment],
        exam_started: bool = False,
        online_redistribution_available: bool = True,
        offline_redistribution_available: bool = True,
        offline_centre_ids: set[str] | None = None,
    ) -> RecoveryPlanReport:
        paper_map = {p.paper_id: p for p in papers}
        offline_centres = offline_centre_ids or set()
        limitations: list[str] = [
            "Zero detected leaked-question overlap does not prove an alternative paper is uncompromised.",
            "A recovery plan is not an executed recovery; original assignments remain unchanged until M1/authority execution.",
        ]

        if not matched_question_ids:
            return RecoveryPlanReport(
                exam_id=exam_id,
                overall_status="REVIEW_REQUIRED",
                exam_started=exam_started,
                redistribution_available=online_redistribution_available or offline_redistribution_available,
                centre_plans=(),
                limitations=tuple(limitations + ["No matched leaked questions to drive paper replacement."]),
            )

        # Build current global selected set
        base_selected_map: dict[str, Paper] = {}
        assignment_set_complete = (
            bool(assignments)
            and len(paper_map) == len(papers)
            and len({assignment.centre_id for assignment in assignments}) == len(assignments)
            and all(assignment.exam_id == exam_id for assignment in assignments)
            and all(paper.exam_id == exam_id for paper in papers)
        )
        for a in assignments:
            if a.selected_paper_id in paper_map:
                base_selected_map[a.centre_id] = paper_map[a.selected_paper_id]
            else:
                assignment_set_complete = False
            if any(candidate_id not in paper_map for candidate_id in a.candidate_paper_ids):
                assignment_set_complete = False
        assignment_set_complete = assignment_set_complete and len(base_selected_map) == len(assignments)
        assignment_state_verified = (
            assignment_set_complete
            and all(assignment.frozen for assignment in assignments)
            and self.assignment_state_verifier is not None
            and self.assignment_state_verifier.verify_assignment_state(exam_id, assignments) is True
        )
        if not assignment_state_verified:
            limitations.append(
                "Trusted verification of the complete frozen assignment state is unavailable or failed; "
                "no alternative paper can be recommended."
            )

        centre_plans: list[CentreRecoveryPlan] = []
        any_blocked = False
        any_viable = False

        for a in assignments:
            cur_paper = paper_map.get(a.selected_paper_id)
            if cur_paper is None:
                continue
            cur_overlap = len(set(cur_paper.question_ids) & matched_question_ids)
            if cur_overlap == 0:
                continue

            is_offline = a.centre_id in offline_centres
            can_redistribute = offline_redistribution_available if is_offline else online_redistribution_available

            alt_evals: list[AlternativePaperEval] = []
            for cand_pid in a.candidate_paper_ids:
                if cand_pid == a.selected_paper_id:
                    continue
                cand_paper = paper_map.get(cand_pid)
                if cand_paper is None:
                    alt_evals.append(
                        AlternativePaperEval(
                            paper_id=cand_pid,
                            leaked_overlap_count=90,
                            ambiguous_overlap_count=0,
                            composition_valid=False,
                            global_fairness_status="unavailable",
                            max_fairness_spread=None,
                            viable=False,
                            reason="Candidate paper missing from bank/paper list.",
                        )
                    )
                    continue

                cand_qset = set(cand_paper.question_ids)
                overlap = len(cand_qset & matched_question_ids)
                amb_overlap = len(cand_qset & ambiguous_question_ids)
                comp_valid = len(cand_qset) == 90 and all(c == 9 for c in cand_paper.topic_counts.values())

                # Revalidate global fairness if verifier is available
                if self.fairness_verifier is None:
                    fairness_status = "unavailable"
                    max_spread = None
                    viable = False
                    reason = "FairnessVerifier unavailable; cannot certify global fairness."
                elif not assignment_set_complete:
                    fairness_status = "unavailable"
                    max_spread = None
                    viable = False
                    reason = "Complete exam-scoped assignment set is unavailable; global fairness cannot be certified."
                else:
                    swapped_set = [
                        cand_paper if cid == a.centre_id else p
                        for cid, p in base_selected_map.items()
                    ]
                    f_report = self.fairness_verifier.verify(
                        swapped_set, bank, report_id=f"FR-REC-{a.centre_id}-{cand_pid}"[:64]
                    )
                    max_spread = max((s.spread for s in f_report.spreads), default=0.0)
                    report_covers_set = (
                        f_report.exam_id == exam_id
                        and len(f_report.paper_ids) == len(swapped_set)
                        and set(f_report.paper_ids) == {paper.paper_id for paper in swapped_set}
                    )
                    if (
                        f_report.passed
                        and f_report.all_constraints_satisfied
                        and report_covers_set
                        and max_spread <= MAX_EXPECTED_SCORE_SPREAD
                    ):
                        fairness_status = "passed"
                        viable = (
                            assignment_state_verified
                            and comp_valid
                            and (overlap < cur_overlap)
                            and a.frozen
                            and can_redistribute
                            and not exam_started
                        )
                        if viable:
                            reason = "Viable alternative pending external approval and M1 recommitment."
                        elif not assignment_state_verified:
                            reason = "Assignment state is not verified by a trusted adapter; no alternative may be recommended."
                        else:
                            reason = "Fairness passed, but blocked by exposure/redistribution/exam-started constraints."
                    else:
                        fairness_status = "failed"
                        viable = False
                        reason = (
                            "Global fairness verifier did not return a passing report for the complete proposed "
                            f"exam assignment set (max spread={max_spread:.3f})."
                        )

                alt_evals.append(
                    AlternativePaperEval(
                        paper_id=cand_pid,
                        leaked_overlap_count=overlap,
                        ambiguous_overlap_count=amb_overlap,
                        composition_valid=comp_valid,
                        global_fairness_status=fairness_status,
                        assignment_state_verified=assignment_state_verified,
                        max_fairness_spread=max_spread,
                        viable=viable,
                        reason=reason,
                    )
                )

            alt_evals.sort(key=lambda e: (not e.viable, e.leaked_overlap_count, e.ambiguous_overlap_count, e.paper_id))
            viable_alts = [e for e in alt_evals if e.viable]

            c_notes: list[str] = []
            if exam_started:
                c_notes.append("Examination has already started; replacement blocked without authority override.")
            if not can_redistribute:
                c_notes.append("Redistribution channel unavailable for this centre.")
            if not a.frozen:
                c_notes.append("Assignment is not in verified frozen state.")
            if not assignment_state_verified:
                c_notes.append("Trusted complete assignment-state verification is unavailable or failed.")

            if viable_alts:
                status = "APPROVAL_REQUIRED"
                rec_pid = viable_alts[0].paper_id
                any_viable = True
            elif any(e.global_fairness_status == "unavailable" for e in alt_evals):
                status = "REVIEW_REQUIRED"
                rec_pid = None
                any_blocked = True
            else:
                status = "BLOCKED"
                rec_pid = None
                any_blocked = True

            centre_plans.append(
                CentreRecoveryPlan(
                    centre_id=a.centre_id,
                    current_selected_paper_id=a.selected_paper_id,
                    current_exposure_count=cur_overlap,
                    recommended_paper_id=rec_pid,
                    status=status,
                    alternatives=tuple(alt_evals),
                    requires_m1_recommitment=True,
                    notes=tuple(c_notes),
                )
            )

        recommended_plans = [p for p in centre_plans if p.recommended_paper_id is not None]
        if len(recommended_plans) > 1 and self.fairness_verifier is not None:
            proposed_selected_map = dict(base_selected_map)
            for plan in recommended_plans:
                proposed_selected_map[plan.centre_id] = paper_map[plan.recommended_paper_id]
            proposed_report = self.fairness_verifier.verify(
                list(proposed_selected_map.values()),
                bank,
                report_id="FR-REC-COMBINED"[:64],
            )
            proposed_spread = max((s.spread for s in proposed_report.spreads), default=0.0)
            proposed_covers_set = (
                proposed_report.exam_id == exam_id
                and len(proposed_report.paper_ids) == len(proposed_selected_map)
                and set(proposed_report.paper_ids)
                == {paper.paper_id for paper in proposed_selected_map.values()}
            )
            if (
                not proposed_report.passed
                or not proposed_report.all_constraints_satisfied
                or not proposed_covers_set
                or proposed_spread > MAX_EXPECTED_SCORE_SPREAD
            ):
                reason = (
                    "Combined proposed assignment set failed global fairness verification "
                    f"(spread={proposed_spread:.3f} > {MAX_EXPECTED_SCORE_SPREAD})."
                )
                centre_plans = [
                    CentreRecoveryPlan(
                        centre_id=plan.centre_id,
                        current_selected_paper_id=plan.current_selected_paper_id,
                        current_exposure_count=plan.current_exposure_count,
                        recommended_paper_id=None,
                        status="REVIEW_REQUIRED",
                        alternatives=tuple(
                            AlternativePaperEval(
                                paper_id=e.paper_id,
                                leaked_overlap_count=e.leaked_overlap_count,
                                ambiguous_overlap_count=e.ambiguous_overlap_count,
                                composition_valid=e.composition_valid,
                                global_fairness_status=e.global_fairness_status,
                                assignment_state_verified=e.assignment_state_verified,
                                max_fairness_spread=e.max_fairness_spread,
                                viable=False,
                                reason=reason,
                            )
                            if e.paper_id == plan.recommended_paper_id
                            else e
                            for e in plan.alternatives
                        ),
                        requires_m1_recommitment=plan.requires_m1_recommitment,
                        notes=plan.notes + ("No combined recommendation issued; reassess after an authorized assignment update.",),
                    )
                    if plan.recommended_paper_id is not None
                    else plan
                    for plan in centre_plans
                ]
                any_viable = False
                any_blocked = False

        overall = "APPROVAL_REQUIRED" if (any_viable and not any_blocked) else ("REVIEW_REQUIRED" if centre_plans else "BLOCKED")
        if any_blocked and any_viable:
            overall = "REVIEW_REQUIRED"
        elif any_blocked and not any_viable:
            overall = "BLOCKED"

        return RecoveryPlanReport(
            exam_id=exam_id,
            overall_status=overall,
            exam_started=exam_started,
            redistribution_available=online_redistribution_available or offline_redistribution_available,
            centre_plans=tuple(centre_plans),
            limitations=tuple(limitations),
        )
