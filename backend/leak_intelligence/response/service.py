"""GhostResponse service orchestrating playbooks, authorization, execution, and recovery."""

from __future__ import annotations

from typing import Any

from backend.core.interfaces import FairnessVerifier
from backend.leak_intelligence.brain.events import CallerContext, SecurityEvent
from backend.leak_intelligence.brain.orchestrator import (
    GhostBrainOrchestrator,
    ProductionGhostBrainIntegrationPending,
)
from backend.leak_intelligence.brain.policy import ActionRecommendation
from backend.leak_intelligence.brain.risk import RiskAssessment

from .actions import ResponseActionRecord, ResponseActionState, ResponseStore
from .authorization import ApprovalToken, ApprovalVerifier, AuthorizationGateway
from .execution import ActionExecutionAdapter, ActionExecutor, ExecutorConfig
from .playbooks import PlaybookPlan, build_playbook_actions
from .recovery import AssignmentStateVerifier, RecoveryPlanReport, RecoveryPlanner


class GhostResponseService:
    """Execution-controlled incident response and recovery service."""

    def __init__(
        self,
        brain: GhostBrainOrchestrator,
        *,
        approval_verifier: ApprovalVerifier | None = None,
        execution_adapter: ActionExecutionAdapter | None = None,
        fairness_verifier: FairnessVerifier | None = None,
        assignment_state_verifier: AssignmentStateVerifier | None = None,
        executor_config: ExecutorConfig | None = None,
    ) -> None:
        if not isinstance(brain, GhostBrainOrchestrator):
            raise ProductionGhostBrainIntegrationPending(
                "GhostResponse is not integrated with M1 production authorization, execution, or assignment verification."
            )
        self.brain = brain
        self.store = ResponseStore(brain.storage)
        self.auth_gateway = AuthorizationGateway(self.store, verifier=approval_verifier)
        self.executor = ActionExecutor(
            self.store,
            self.auth_gateway,
            adapter=execution_adapter,
            config=executor_config,
        )
        self.recovery_planner = RecoveryPlanner(
            fairness_verifier=fairness_verifier,
            assignment_state_verifier=assignment_state_verifier,
        )

    def plan_for_incident(self, incident_id: str, *, initiator_id: str = "ghostresponse") -> PlaybookPlan:
        inc = self.brain.get_incident(incident_id)
        if inc is None:
            raise KeyError(f"Unknown incident_id: {incident_id}")
        assessments = self.brain.get_assessment(incident_id)
        if not assessments:
            raise ValueError(f"Incident {incident_id} has no assessment yet.")
        latest = assessments[-1]
        assessment_ver = int(latest["version"])
        a_dict = latest["assessment"]
        from backend.leak_intelligence.brain.risk import SeverityLevel

        assessment = RiskAssessment(
            policy_version=a_dict["policy_version"],
            overall_severity=SeverityLevel(a_dict["overall_severity"]),
            content_authenticity=a_dict["content_authenticity"],
            attribution_confidence=a_dict["attribution_confidence"],
            evidence_integrity=a_dict["evidence_integrity"],
            disclosure_timing=a_dict["disclosure_timing"],
            examination_impact=a_dict["examination_impact"],
            potential_question_exposure=a_dict["potential_question_exposure"],
            potential_centre_exposure=a_dict["potential_centre_exposure"],
            incident_urgency=a_dict["incident_urgency"],
            evidence_completeness=a_dict["evidence_completeness"],
            audit_integrity_risk=a_dict["audit_integrity_risk"],
            individual_guilt_established=a_dict["individual_guilt_established"],
            reasons=tuple(a_dict["reasons"]),
            limitations=tuple(a_dict["limitations"]),
        )
        events = [SecurityEvent.model_validate(e) for e in inc["events"]]
        raw_recs = self.brain.get_recommendations(incident_id)
        from backend.leak_intelligence.brain.policy import RecommendationActionType

        recs = [
            ActionRecommendation(
                action_id=r["action_id"],
                incident_id=r["incident_id"],
                action_type=RecommendationActionType(r["action_type"]),
                priority=r["priority"],
                reason=r["reason"],
                supporting_evidence_refs=tuple(r["supporting_evidence_refs"]),
                required_preconditions=tuple(r["required_preconditions"]),
                authorization_required=r["authorization_required"],
                idempotency_key=r["idempotency_key"],
                policy_version=r["policy_version"],
            )
            for r in raw_recs
        ]
        plan = build_playbook_actions(
            incident_id=incident_id,
            exam_id=inc["exam_id"],
            assessment_version=assessment_ver,
            assessment=assessment,
            events=events,
            recommendations=recs,
            initiator_id=initiator_id,
        )
        for act in plan.actions:
            self.store.create_action(act, reason=f"playbook:{plan.playbook_name}")
        return plan

    def execute_action(
        self,
        action_id: str,
        *,
        caller: CallerContext,
        approval: ApprovalToken | None = None,
        current_assignment_commitment: str | None = None,
    ) -> dict[str, Any]:
        rec = self.store.get_action(action_id)
        if rec is None:
            raise KeyError(f"Unknown action_id: {action_id}")
        assessments = self.brain.get_assessment(rec.incident_id)
        cur_ver = int(assessments[-1]["version"]) if assessments else None
        updated = self.executor.execute_action(
            action_id,
            caller=caller,
            approval=approval,
            current_assessment_version=cur_ver,
            current_assignment_commitment=current_assignment_commitment,
        )
        return updated.to_dict()

    def plan_recovery(
        self,
        incident_id: str,
        *,
        exam_started: bool = False,
        online_redistribution_available: bool = True,
        offline_redistribution_available: bool = True,
        offline_centre_ids: set[str] | None = None,
    ) -> RecoveryPlanReport:
        inc = self.brain.get_incident(incident_id)
        if inc is None:
            raise KeyError(f"Unknown incident_id: {incident_id}")
        assessments = self.brain.get_assessment(incident_id)
        matched_qids: set[str] = set()
        if assessments and assessments[-1]["leak_report"]:
            for m in assessments[-1]["leak_report"]["item_matches"]:
                if m.get("question_id"):
                    matched_qids.add(m["question_id"])
        bank, papers, assignments = self.brain.data_provider.get_exam_data(inc["exam_id"])
        return self.recovery_planner.plan_recovery(
            exam_id=inc["exam_id"],
            matched_question_ids=matched_qids,
            ambiguous_question_ids=set(),
            bank=bank,
            papers=papers,
            assignments=assignments,
            exam_started=exam_started,
            online_redistribution_available=online_redistribution_available,
            offline_redistribution_available=offline_redistribution_available,
            offline_centre_ids=offline_centre_ids,
        )

    def get_action(self, action_id: str) -> dict[str, Any] | None:
        rec = self.store.get_action(action_id)
        return rec.to_dict() if rec else None

    def list_actions(self, *, incident_id: str | None = None) -> list[dict[str, Any]]:
        return [a.to_dict() for a in self.store.list_actions(incident_id=incident_id)]


def make_ghostresponse(
    brain: GhostBrainOrchestrator,
    *,
    approval_verifier: ApprovalVerifier | None = None,
    execution_adapter: ActionExecutionAdapter | None = None,
    fairness_verifier: FairnessVerifier | None = None,
    assignment_state_verifier: AssignmentStateVerifier | None = None,
    executor_config: ExecutorConfig | None = None,
) -> GhostResponseService:
    """Factory for GhostResponseService."""
    return GhostResponseService(
        brain,
        approval_verifier=approval_verifier,
        execution_adapter=execution_adapter,
        fairness_verifier=fairness_verifier,
        assignment_state_verifier=assignment_state_verifier,
        executor_config=executor_config,
    )
