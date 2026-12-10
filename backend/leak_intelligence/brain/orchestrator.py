"""GhostBrain headless security intelligence orchestrator (Member 3)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, Sequence, runtime_checkable

from backend.leak_intelligence.investigator import GhostTraceInvestigator
from backend.leak_intelligence.ingestion import EvidenceIngestor
from backend.leak_intelligence.simulator import generate_synthetic_world
from backend.schemas.models import CentreAssignment, LeakSubmission, Paper, Question

from .audit import ReadOnlyAuditAdapter
from .correlation import CorrelationEngine
from .evidence import (
    EvidenceStoreAdapter,
    FailClosedProductionEvidenceStore,
    LocalSyntheticEvidenceStore,
)
from .events import (
    CallerContext,
    EventCategory,
    ProvenanceStatus,
    SecurityEvent,
)
from .gateway import EventGateway, GatewayConfig
from .incidents import IncidentManager, IncidentState
from .policy import ActionRecommendation, DecisionEngine
from .risk import RiskAssessment, RiskAssessor
from .storage import GhostBrainStorage

if TYPE_CHECKING:
    from .production import (
        ForensicContextAuditAdapter,
        ForensicContextExamDataProvider,
        M1EvidencePortAdapter,
        ProductionGhostBrainService,
    )


@runtime_checkable
class ExamDataProvider(Protocol):
    """Injectable provider for exam-scoped bank, papers, and assignments."""

    def get_exam_data(
        self, exam_id: str
    ) -> tuple[Sequence[Question], Sequence[Paper], Sequence[CentreAssignment]]:
        ...


class SyntheticExamDataProvider:
    """Deterministic synthetic exam data provider for standalone testing."""

    def __init__(self, *, num_questions: int = 450, num_centres: int = 10, seed: int = 42) -> None:
        self._num_questions = num_questions
        self._num_centres = num_centres
        self._seed = seed
        self._cache: dict[str, tuple[Sequence[Question], Sequence[Paper], Sequence[CentreAssignment]]] = {}

    def get_exam_data(
        self, exam_id: str
    ) -> tuple[Sequence[Question], Sequence[Paper], Sequence[CentreAssignment]]:
        if exam_id not in self._cache:
            world = generate_synthetic_world(
                exam_id=exam_id,
                num_questions=self._num_questions,
                num_centres=self._num_centres,
                seed=self._seed,
            )
            self._cache[exam_id] = (world.bank, world.papers, world.assignments)
        return self._cache[exam_id]


@dataclass(frozen=True)
class OrchestratorConfig:
    max_retries: int = 3
    max_pending_jobs: int = 200
    synthetic_mode: bool = False


class ProductionGhostBrainIntegrationPending(RuntimeError):
    """Raised rather than substituting synthetic data for an M1 forensic context."""


class GhostBrainOrchestrator:
    """Coordinates event ingestion, persistence, GhostTrace, correlation, risk, and policy."""

    def __init__(
        self,
        *,
        storage: GhostBrainStorage | None = None,
        data_provider: ExamDataProvider | None = None,
        investigator: GhostTraceInvestigator | None = None,
        evidence_store: EvidenceStoreAdapter | None = None,
        audit_adapter: ReadOnlyAuditAdapter | None = None,
        gateway_config: GatewayConfig | None = None,
        config: OrchestratorConfig | None = None,
        evidence_dir: Path | None = None,
    ) -> None:
        self.config = config or OrchestratorConfig()
        if not self.config.synthetic_mode:
            raise ProductionGhostBrainIntegrationPending(
                "GhostBrainOrchestrator is synthetic-only; use make_ghostbrain(context=...) for production."
            )
        self.storage = storage or GhostBrainStorage(":memory:")
        self.data_provider = data_provider or SyntheticExamDataProvider()
        self.investigator = investigator or GhostTraceInvestigator()
        if evidence_store is not None:
            self.evidence_store = evidence_store
        elif self.config.synthetic_mode and evidence_dir is not None:
            self.evidence_store = LocalSyntheticEvidenceStore(evidence_dir)
        elif self.config.synthetic_mode:
            self.evidence_store = LocalSyntheticEvidenceStore(Path(".ghostbrain_synthetic_evidence"))
        else:
            self.evidence_store = FailClosedProductionEvidenceStore()

        self.audit_adapter = audit_adapter or ReadOnlyAuditAdapter()
        self.gateway = EventGateway(config=gateway_config)
        self.incidents = IncidentManager(self.storage)
        self.correlator = CorrelationEngine()
        self.risk_assessor = RiskAssessor()
        self.decision_engine = DecisionEngine()
        self._ev_ingestor = EvidenceIngestor()

    def ingest_event(
        self,
        raw_event: dict[str, Any],
        caller: CallerContext,
        *,
        incident_id: str | None = None,
    ) -> dict[str, Any]:
        pending_count = len(self.storage.list_pending_jobs(max_retries=self.config.max_retries))
        res = self.gateway.ingest(raw_event, caller, current_queue_depth=pending_count)
        event = res.event

        if res.status == "replayed":
            existing = self._find_incident_for_exam(event.exam_id, incident_id)
            return {
                "status": "replayed",
                "event_id": event.event_id,
                "incident_id": existing["incident_id"] if existing else None,
            }

        target_inc = self._resolve_or_create_incident(event, incident_id)
        inc_id = target_inc["incident_id"]
        self.incidents.attach_event(inc_id, event, res.content_sha256)

        if target_inc["state"] == IncidentState.DETECTED.value:
            self.incidents.transition(inc_id, IncidentState.VALIDATING, reason="gateway_accepted")
            self.incidents.transition(inc_id, IncidentState.VALIDATED, reason="provenance_checked")

        # Enqueue reassessment job
        job_id = f"JOB-{inc_id}-{event.event_id}"[:64]
        self.storage.enqueue_job(
            job_id=job_id,
            incident_id=inc_id,
            leak_submission_dict=None,
            now=event.received_at,
        )
        return {
            "status": "accepted",
            "event_id": event.event_id,
            "incident_id": inc_id,
            "provenance": event.provenance.value,
        }

    def submit_leak(
        self,
        submission: LeakSubmission,
        caller: CallerContext,
        *,
        incident_id: str | None = None,
    ) -> dict[str, Any]:
        ev_record = self._ev_ingestor.ingest_submission(submission)
        raw_event = {
            "event_id": f"EV-{submission.leak_id}"[:64],
            "exam_id": submission.exam_id,
            "category": EventCategory.SUSPECTED_LEAK_RECEIVED.value,
            "source_component": caller.caller_id,
            "source_event_id": submission.leak_id,
            "observed_at": submission.received_at,
            "evidence_sha256": ev_record.evidence_sha256,
            "payload": {"item_count": len(submission.items), "leak_id": submission.leak_id},
        }
        pending_count = len(self.storage.list_pending_jobs(max_retries=self.config.max_retries))
        res = self.gateway.ingest(raw_event, caller, current_queue_depth=pending_count)
        event = res.event

        if res.status == "replayed":
            existing = self._find_incident_for_exam(event.exam_id, incident_id)
            return {
                "status": "replayed",
                "event_id": event.event_id,
                "incident_id": existing["incident_id"] if existing else None,
            }

        target_inc = self._resolve_or_create_incident(event, incident_id)
        inc_id = target_inc["incident_id"]
        self.incidents.attach_event(inc_id, event, res.content_sha256)

        custody = self.evidence_store.store(
            ev_record, provenance=caller.provenance.value, incident_id=inc_id
        )
        self.incidents.attach_custody(custody, inc_id)

        if target_inc["state"] == IncidentState.DETECTED.value:
            self.incidents.transition(inc_id, IncidentState.VALIDATING, reason="leak_submission_validating")
            self.incidents.transition(inc_id, IncidentState.VALIDATED, reason="evidence_custody_recorded")

        job_id = f"JOB-{inc_id}-{submission.leak_id}"[:64]
        self.storage.enqueue_job(
            job_id=job_id,
            incident_id=inc_id,
            leak_submission_dict=submission.model_dump(mode="json"),
            now=event.received_at,
        )
        return {
            "status": "accepted",
            "event_id": event.event_id,
            "incident_id": inc_id,
            "evidence_sha256": ev_record.evidence_sha256,
        }

    def process_pending(self) -> dict[str, Any]:
        """Process all pending/retryable jobs with failure isolation."""
        jobs = self.storage.list_pending_jobs(max_retries=self.config.max_retries)
        processed = 0
        failed = 0
        for job in jobs:
            inc_id = job["incident_id"]
            job_id = job["job_id"]
            try:
                self._process_single_job(job)
                self.storage.mark_job_done(job_id, now=self._now())
                processed += 1
            except Exception as exc:
                failed += 1
                self.storage.mark_job_failed(
                    job_id, f"{type(exc).__name__}: {exc}", now=self._now(), retryable=True
                )
                inc = self.storage.get_incident(inc_id)
                if inc and inc["state"] != IncidentState.FAILED.value:
                    try:
                        self.incidents.transition(
                            inc_id,
                            IncidentState.FAILED,
                            reason="job_processing_error",
                            last_error=f"{type(exc).__name__}: {exc}",
                        )
                    except Exception:
                        pass
        return {"processed": processed, "failed": failed}

    def _process_single_job(self, job: dict[str, Any]) -> None:
        inc_id = job["incident_id"]
        inc = self.storage.get_incident(inc_id)
        if inc is None:
            raise KeyError(f"Missing incident {inc_id}")
        exam_id = inc["exam_id"]
        state = IncidentState(inc["state"])
        if state in (IncidentState.VALIDATED, IncidentState.ASSESSED, IncidentState.FAILED):
            self.incidents.transition(inc_id, IncidentState.INVESTIGATING, reason="processing_pending_job")

        raw_events = self.storage.get_incident_events(inc_id)
        events = [SecurityEvent.model_validate(e) for e in raw_events]

        leak_report = None
        exposure_dict: dict[str, Any] | None = None
        if job["leak_submission_json"]:
            sub = LeakSubmission.model_validate(json.loads(job["leak_submission_json"]))
            bank, papers, assignments = self.data_provider.get_exam_data(exam_id)
            leak_report, bundle = self.investigator.investigate_detailed(
                sub, bank, papers, assignments
            )
            exposure_dict = bundle.exposure
        else:
            # Reuse latest leak_report if already assessed previously
            prev = self.storage.get_assessments(inc_id)
            if prev and prev[-1]["leak_report"]:
                from backend.schemas.models import LeakReport
                leak_report = LeakReport.model_validate(prev[-1]["leak_report"])
                exposure_dict = {
                    "matched_original_questions": prev[-1]["assessment"].get("potential_question_exposure", 0),
                    "affected_centres": [{}] * prev[-1]["assessment"].get("potential_centre_exposure", 0),
                }

        audit_status = self.audit_adapter.verify_exam_audit(exam_id)
        corr = self.correlator.correlate(
            exam_id, events, leak_report=leak_report, audit_chain_status=audit_status.chain_status
        )
        assessment = self.risk_assessor.assess(
            events=events,
            correlation=corr,
            leak_report=leak_report,
            exposure_dict=exposure_dict,
            audit_status=audit_status,
        )
        recs = self.decision_engine.recommend(
            incident_id=inc_id,
            events=events,
            assessment=assessment,
            leak_report=leak_report,
            audit_status=audit_status,
        )

        self.storage.save_assessment(
            incident_id=inc_id,
            now=self._now(),
            assessment_dict=assessment.to_dict(),
            leak_report_dict=leak_report.model_dump(mode="json") if leak_report else None,
        )
        self.storage.save_recommendations(inc_id, [r.to_dict() for r in recs])
        self.incidents.transition(inc_id, IncidentState.ASSESSED, reason="assessment_completed")

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        inc = self.storage.get_incident(incident_id)
        if inc is None:
            return None
        return {
            **inc,
            "transitions": self.storage.get_transitions(incident_id),
            "events": self.storage.get_incident_events(incident_id),
        }

    def get_assessment(self, incident_id: str) -> list[dict[str, Any]]:
        return self.storage.get_assessments(incident_id)

    def get_recommendations(self, incident_id: str) -> list[dict[str, Any]]:
        return self.storage.get_recommendations(incident_id)

    def _find_incident_for_exam(self, exam_id: str, incident_id: str | None) -> dict[str, Any] | None:
        if incident_id:
            return self.storage.get_incident(incident_id)
        for inc in self.storage.list_incidents(exam_id=exam_id):
            if inc["state"] not in (IncidentState.RESOLVED.value, IncidentState.DISMISSED.value):
                return inc
        return None

    def _resolve_or_create_incident(self, event: SecurityEvent, incident_id: str | None) -> dict[str, Any]:
        if incident_id:
            existing = self.storage.get_incident(incident_id)
            if existing is not None:
                if existing["exam_id"] != event.exam_id:
                    raise ValueError(
                        f"Cross-exam association rejected: incident {incident_id} belongs to {existing['exam_id']}, "
                        f"not {event.exam_id}."
                    )
                return existing
            return self.incidents.create_incident(incident_id, event.exam_id)

        existing = self._find_incident_for_exam(event.exam_id, None)
        if existing is not None:
            return existing
        new_id = f"INC-{event.exam_id}-{event.event_id}"[:64]
        return self.incidents.create_incident(new_id, event.exam_id)

    @staticmethod
    def _now() -> str:
        from .events import utc_now_iso
        return utc_now_iso()


def make_ghostbrain(
    *,
    context: object | None = None,
    db_path: str | Path | None = None,
    data_provider: ExamDataProvider | ForensicContextExamDataProvider | None = None,
    evidence_dir: Path | None = None,
    synthetic_mode: bool = False,
    evidence_store: EvidenceStoreAdapter | M1EvidencePortAdapter | None = None,
    audit_adapter: ReadOnlyAuditAdapter | ForensicContextAuditAdapter | None = None,
) -> GhostBrainOrchestrator | ProductionGhostBrainService:
    """Create the explicitly synthetic service or the separately backed M1 production service."""
    if context is not None:
        if synthetic_mode or db_path is not None or evidence_dir is not None:
            raise ProductionGhostBrainIntegrationPending(
                "Production GhostBrain cannot use synthetic mode or local GhostBrain storage."
            )
        from backend.forensics.integration import ForensicContext
        from .production import (
            ForensicContextAuditAdapter,
            ForensicContextExamDataProvider,
            M1EvidencePortAdapter,
            ProductionGhostBrainService,
        )

        if not isinstance(context, ForensicContext):
            raise ProductionGhostBrainIntegrationPending("A real M1 ForensicContext is required.")
        if data_provider is not None and not (
            isinstance(data_provider, ForensicContextExamDataProvider)
            and data_provider.matches_context(context)
        ):
            raise ProductionGhostBrainIntegrationPending(
                "Production requires a context-bound investigator-authorized data provider."
            )
        if evidence_store is not None and not (
            isinstance(evidence_store, M1EvidencePortAdapter)
            and evidence_store.matches_context(context)
        ):
            raise ProductionGhostBrainIntegrationPending(
                "Production requires the context-bound M1 EvidencePort adapter."
            )
        if audit_adapter is not None and not (
            isinstance(audit_adapter, ForensicContextAuditAdapter)
            and audit_adapter.matches_context(context)
        ):
            raise ProductionGhostBrainIntegrationPending(
                "Production requires the context-bound verified M1 audit adapter."
            )
        return ProductionGhostBrainService(
            context,
            data_provider=data_provider,
            evidence_store=evidence_store,
            audit_adapter=audit_adapter,
        )
    if not synthetic_mode:
        raise ProductionGhostBrainIntegrationPending(
            "Production GhostBrain requires an M1 ForensicContext; synthetic mode must be explicitly enabled."
        )
    storage = GhostBrainStorage(db_path=db_path or ":memory:")
    return GhostBrainOrchestrator(
        storage=storage,
        data_provider=data_provider,
        evidence_dir=evidence_dir,
        evidence_store=evidence_store,
        audit_adapter=audit_adapter,
        config=OrchestratorConfig(synthetic_mode=synthetic_mode),
    )
