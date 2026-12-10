"""M1-backed GhostBrain service. No local production database or evidence vault is created."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from typing import Any

from backend.forensics.incidents import IncidentStore
from backend.forensics.integration import (
    GHOSTBRAIN,
    ForensicContext,
    ForensicInputs,
)
from backend.forensics.models import (
    AuditSnapshot,
    CheckpointStatus,
    ConfirmationStatus,
    ContextBinding,
    VerificationStatus,
)
from backend.forensics.vault import (
    Actor,
    EvidenceForbidden,
    EvidenceInvalid,
    EvidenceNotFound,
    EvidenceRecord,
)
from backend.leak_intelligence.investigator import GhostTraceInvestigator
from backend.leak_intelligence.uncertainty import attribution_score
from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import AuditAction, LeakReport, LeakSubmission

from .audit import AuditVerificationStatus
from .correlation import CorrelationEngine, CorrelationResult
from .events import CallerContext, EventCategory, ProvenanceStatus, SecurityEvent
from .gateway import EventGateway
from .policy import DecisionEngine
from .risk import RiskAssessor

_DERIVED_STORE_LOCK = threading.RLock()
_RELEVANT_AUDIT_ACTIONS = frozenset(
    {
        AuditAction.RELEASE_ONLINE,
        AuditAction.RELEASE_OFFLINE_TOKEN_ISSUED,
        AuditAction.PACKAGE_DECRYPTED,
        AuditAction.DECRYPT_REJECTED,
        AuditAction.AUTH_REJECTED,
        AuditAction.INVALID_TOKEN,
        AuditAction.INTEGRITY_FAILURE,
        AuditAction.CANDIDATE_SESSION,
    }
)


class ProductionGhostBrainIntegrationError(RuntimeError):
    """Production service dependencies or authorization are unavailable."""


def _require_investigator(actor: Actor) -> None:
    if not isinstance(actor, Actor) or actor.role != "investigator":
        raise EvidenceForbidden("an authenticated investigator-scoped actor is required")


def _require_incident_reader(actor: Actor) -> None:
    if not isinstance(actor, Actor) or actor.role not in {"investigator", "admin"}:
        raise EvidenceForbidden("an authenticated investigator or admin actor is required")


class ForensicContextExamDataProvider:
    """Gets exam-scoped inputs only through M1's investigator-checked public API."""

    def __init__(self, context: ForensicContext) -> None:
        self._context = context

    def matches_context(self, context: ForensicContext) -> bool:
        return self._context is context

    def get_forensic_inputs(
        self, exam_id: str, *, actor: Actor, grant_id: str | None = None
    ) -> ForensicInputs:
        _require_investigator(actor)
        inputs = self._context.forensic_inputs(exam_id, actor, grant_id=grant_id)
        if inputs.exam_id != exam_id:
            raise ProductionGhostBrainIntegrationError("M1 returned forensic inputs for a different exam.")
        return inputs


class M1EvidencePortAdapter:
    """Restricts GhostBrain to M1 evidence metadata, integrity checks, links, and derived writes."""

    def __init__(self, context: ForensicContext) -> None:
        self._context = context
        self._port = context.evidence

    def matches_context(self, context: ForensicContext) -> bool:
        return self._context is context

    def verify_original(self, exam_id: str, evidence_id: str) -> EvidenceRecord:
        record = self._port.metadata(exam_id, evidence_id)
        if record.exam_id != exam_id or record.kind != "original":
            raise EvidenceInvalid("source evidence must be an original belonging to this exam")
        status = self._port.verify(exam_id, evidence_id)
        if status["integrity_status"] != "intact" or status["sha256"] != record.sha256:
            raise EvidenceInvalid("source evidence failed M1 integrity verification")
        return record

    def link_incident(self, exam_id: str, evidence_id: str, incident_id: str) -> None:
        self._port.link_incident(exam_id, evidence_id, incident_id)

    def store_derived(
        self,
        exam_id: str,
        parent_evidence_id: str,
        data: bytes,
        *,
        incident_id: str,
        kind: str = "derived:artifact",
    ) -> EvidenceRecord:
        if kind == "original":
            raise EvidenceInvalid("GhostBrain may not write original evidence")
        digest = hashlib.sha256(data).hexdigest()
        with _DERIVED_STORE_LOCK:
            for record in self._port.list(exam_id):
                if (
                    record.kind == kind
                    and record.parent_evidence_id == parent_evidence_id
                    and record.sha256 == digest
                ):
                    status = self._port.verify(exam_id, record.evidence_id)
                    if status["integrity_status"] != "intact":
                        raise EvidenceInvalid("existing derived evidence failed integrity verification")
                    if incident_id not in record.incident_ids:
                        self._port.link_incident(exam_id, record.evidence_id, incident_id)
                    return record
            return self._port.store_derived(
                exam_id,
                parent_evidence_id,
                data,
                kind=kind,
                incident_id=incident_id,
            )


@dataclass(frozen=True)
class ForensicAuditVerificationStatus(AuditVerificationStatus):
    """Keeps independent M1 event, chain, checkpoint, anchor, and sync results."""

    snapshot_sha256: str = ""
    input_snapshot_sha256: str = ""
    release_snapshot_sha256: str = ""
    signature_statuses: tuple[str, ...] = ()
    event_statuses: tuple[str, ...] = ()
    chain_statuses: tuple[str, ...] = ()
    checkpoint_statuses: tuple[str, ...] = ()
    anchor_statuses: tuple[str, ...] = ()
    synchronization_statuses: tuple[str, ...] = ()
    release_statuses: tuple[str, ...] = ()
    events: tuple[SecurityEvent, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "chain_status": self.chain_status,
            "checkpoint_status": self.checkpoint_status,
            "events_trusted": self.events_trusted,
            "notes": list(self.notes),
            "snapshot_sha256": self.snapshot_sha256,
            "input_snapshot_sha256": self.input_snapshot_sha256,
            "release_snapshot_sha256": self.release_snapshot_sha256,
            "signature_statuses": list(self.signature_statuses),
            "event_statuses": list(self.event_statuses),
            "chain_statuses": list(self.chain_statuses),
            "checkpoint_statuses": list(self.checkpoint_statuses),
            "anchor_statuses": list(self.anchor_statuses),
            "synchronization_statuses": list(self.synchronization_statuses),
            "release_statuses": list(self.release_statuses),
        }

    def to_bounded_dict(self, sample: int = 25) -> dict[str, Any]:
        """Bounded projection for persistence and HTTP (D048). Per-event lists grow with the exam (thousands of
        audit events at 500 centres) and exceeded M1's 64 KiB incident-entry limit. Every independent state is
        kept; per-event results become counts by status plus a capped sample of the NON-verified ones. The full
        snapshot stays verifiable through ``snapshot_sha256`` (M1 audit-snapshot route)."""
        def summarise(entries: tuple[str, ...], ok: str) -> dict[str, Any]:
            counts: dict[str, int] = {}
            bad: list[str] = []
            for e in entries:
                status = e.rsplit(":", 1)[-1]
                counts[status] = counts.get(status, 0) + 1
                if status != ok:
                    bad.append(e)
            return {"total": len(entries), "by_status": dict(sorted(counts.items())),
                    "not_verified_sample": bad[:sample], "not_verified_truncated": max(0, len(bad) - sample)}

        out = self.to_dict()
        out["event_statuses"] = summarise(self.event_statuses, "verified")
        out["signature_statuses"] = summarise(self.signature_statuses, "verified")
        if len(self.release_statuses) > sample:
            combos: dict[str, int] = {}
            for e in self.release_statuses:          # "<centre>:<confirmation>:<binding>:<signature>"
                key = e.split(":", 1)[-1]
                combos[key] = combos.get(key, 0) + 1
            out["release_statuses"] = {"total": len(self.release_statuses), "by_status": dict(sorted(combos.items())),
                                       "sample": list(self.release_statuses[:sample])}
        out["notes"] = list(self.notes[:sample])
        out["projection"] = "bounded"
        return out


class ForensicContextAuditAdapter:
    """Adapts verified M1 snapshots; a token issue is never treated as decryption."""

    def __init__(self, context: ForensicContext) -> None:
        self._context = context

    def matches_context(self, context: ForensicContext) -> bool:
        return self._context is context

    def verify_exam_audit(
        self, exam_id: str, *, inputs: ForensicInputs
    ) -> ForensicAuditVerificationStatus:
        snapshot = self._context.audit_snapshot(exam_id)
        release = self._context.release_evidence(exam_id)
        if snapshot.exam_id != exam_id or release.exam_id != exam_id:
            raise ProductionGhostBrainIntegrationError("M1 returned an out-of-scope verification snapshot.")

        chain_statuses = tuple(sorted({chain.chain_status.value for chain in snapshot.chains}))
        checkpoint_statuses = tuple(sorted({chain.checkpoint_status.value for chain in snapshot.chains}))
        anchor_statuses = tuple(sorted({chain.anchor_status.value for chain in snapshot.chains}))
        sync_statuses = tuple(sorted({chain.sync_status.value for chain in snapshot.chains}))
        chain_status = self._aggregate_chain_status(snapshot)
        checkpoint_status = self._aggregate_checkpoint_status(snapshot)
        confirmed_releases = {
            record.event_id: record
            for record in release.records
            if record.event_id and record.confirmation_status == ConfirmationStatus.CONFIRMED
        }
        events: list[SecurityEvent] = []
        event_statuses: list[str] = []
        signature_statuses: list[str] = []
        for verified in snapshot.events:
            audit_event = verified.event
            action = audit_event.action
            signature_ok = verified.signature_valid is True
            event_statuses.append(f"{audit_event.event_id}:{verified.status.value}")
            signature_statuses.append(
                f"{audit_event.event_id}:{'verified' if signature_ok else 'invalid_or_unavailable'}"
            )
            if action not in _RELEVANT_AUDIT_ACTIONS:
                continue
            record = confirmed_releases.get(audit_event.event_id)
            verified_chain = verified.chain_status == VerificationStatus.VERIFIED
            trusted = (
                verified.status == VerificationStatus.VERIFIED
                and signature_ok
                and verified_chain
            )
            category = None
            if action == AuditAction.PACKAGE_DECRYPTED:
                if record and self._release_is_verified(record, verified):
                    category = EventCategory.RELEASE_CONFIRMED
                    trusted = True
                else:
                    category = EventCategory.DECRYPTION_UNCONFIRMED
            if category is None:
                category = self._mapped_category(action)
            adapted = SecurityEvent(
                event_id=f"AUD-{audit_event.event_id}"[:64],
                exam_id=exam_id,
                category=category,
                source_component=f"audit:{audit_event.actor_type}",
                source_event_id=audit_event.event_id,
                actor_ref=audit_event.actor_id,
                centre_id=record.centre_id if record else audit_event.centre_id,
                paper_id=record.paper_id if record else None,
                observed_at=audit_event.timestamp,
                received_at=audit_event.received_at or snapshot.taken_at,
                evidence_sha256=audit_event.payload_sha256,
                provenance=(
                    ProvenanceStatus.VERIFIED_INTERNAL
                    if trusted
                    else ProvenanceStatus.UNVERIFIED_EXTERNAL
                ),
                payload={
                    "audit_action": action.value,
                    "audit_event_id": audit_event.event_id,
                    "verification_status": verified.status.value,
                    "signature_valid": verified.signature_valid,
                    "chain_status": verified.chain_status.value,
                    "release_confirmation": (
                        record.confirmation_status.value if record else "not_confirmed"
                    ),
                    "context_binding": record.context_binding.value if record else "none",
                },
            )
            events.append(adapted)

        release_statuses = tuple(
            sorted(
                f"{record.centre_id}:{record.confirmation_status.value}:"
                f"{record.context_binding.value}:"
                f"{record.signature_status.value if record.signature_status else 'unavailable'}:"
                f"{record.audit_chain_status.value if record.audit_chain_status else 'unavailable'}"
                for record in release.records
            )
        )
        notes = tuple(
            [
                *snapshot.notes,
                "A release token is not evidence of decryption.",
                "Offline synchronization pending and unavailable anchors/checkpoints are retained as uncertainty, not tampering.",
                *release.limitations,
            ]
        )
        return ForensicAuditVerificationStatus(
            chain_status=chain_status,
            checkpoint_status=checkpoint_status,
            events_trusted=bool(snapshot.events)
            and all(event.status == VerificationStatus.VERIFIED for event in snapshot.events),
            notes=notes,
            snapshot_sha256=snapshot.snapshot_sha256,
            input_snapshot_sha256=inputs.audit.snapshot_sha256,
            release_snapshot_sha256=release.snapshot_sha256,
            signature_statuses=tuple(signature_statuses),
            event_statuses=tuple(event_statuses),
            chain_statuses=chain_statuses,
            checkpoint_statuses=checkpoint_statuses,
            anchor_statuses=anchor_statuses,
            synchronization_statuses=sync_statuses,
            release_statuses=release_statuses,
            events=tuple(events),
        )

    @staticmethod
    def _aggregate_chain_status(snapshot: AuditSnapshot) -> str:
        statuses = [chain.chain_status for chain in snapshot.chains]
        if any(status == VerificationStatus.INVALID for status in statuses):
            return "chain_invalid"
        if statuses and all(status == VerificationStatus.VERIFIED for status in statuses):
            return "chain_verified"
        return "verification_unavailable"

    @staticmethod
    def _aggregate_checkpoint_status(snapshot: AuditSnapshot) -> str:
        statuses = [chain.checkpoint_status for chain in snapshot.chains]
        if any(status == CheckpointStatus.MISMATCH for status in statuses):
            return "checkpoint_mismatch"
        if statuses and all(status == CheckpointStatus.VERIFIED for status in statuses):
            return "checkpoint_verified"
        return "checkpoint_unavailable"

    @staticmethod
    def _release_is_verified(record: Any, event: Any) -> bool:
        return (
            event.status == VerificationStatus.VERIFIED
            and event.signature_valid is True
            and event.chain_status == VerificationStatus.VERIFIED
            and record.signature_status == VerificationStatus.VERIFIED
            and record.audit_chain_status == VerificationStatus.VERIFIED
            and record.checkpoint_status != CheckpointStatus.MISMATCH
            and record.context_binding != ContextBinding.NONE
        )

    @staticmethod
    def _mapped_category(action: AuditAction) -> EventCategory:
        from .events import _AUDIT_ACTION_MAP

        return _AUDIT_ACTION_MAP.get(action, EventCategory.FORENSIC_ANALYSIS_COMPLETED)


class M1IncidentPersistenceAdapter:
    """Uses the shared append-only M1 IncidentStore with stable idempotency keys."""

    def __init__(self, incidents: IncidentStore) -> None:
        self._incidents = incidents

    def open(self, exam_id: str, *, dedup_key: str, kind: str, summary: str) -> tuple[str, bool]:
        return self._incidents.open_incident(
            exam_id,
            dedup_key=dedup_key,
            kind=kind,
            summary=summary,
            actor=GHOSTBRAIN,
        )

    def append(
        self,
        exam_id: str,
        incident_id: str,
        *,
        entry_type: str,
        idempotency_key: str,
        body: dict[str, Any],
    ) -> tuple[int, bool]:
        return self._incidents.append(
            exam_id,
            incident_id,
            entry_type=entry_type,
            idempotency_key=idempotency_key,
            body=body,
            actor=GHOSTBRAIN,
        )

    def get(self, exam_id: str, incident_id: str, *, actor: Actor) -> dict[str, Any]:
        _require_incident_reader(actor)
        return self._incidents.get(exam_id, incident_id, actor)

    def list(self, exam_id: str, *, actor: Actor) -> list[dict[str, Any]]:
        _require_incident_reader(actor)
        return self._incidents.list(exam_id, actor)

    def append_human_review(
        self,
        exam_id: str,
        incident_id: str,
        *,
        idempotency_key: str,
        decision: str,
        reviewer: Actor,
        comment: str = "",
    ) -> tuple[int, bool]:
        _require_incident_reader(reviewer)
        return self._incidents.append(
            exam_id,
            incident_id,
            entry_type="human_review",
            idempotency_key=idempotency_key,
            body={"decision": decision, "comment": comment[:1000]},
            actor=reviewer,
        )


@dataclass(frozen=True)
class ProductionAnalysisResult:
    incident_id: str
    exam_id: str
    status: str
    source_evidence_id: str
    report: LeakReport | None
    bundle_evidence_id: str | None
    risk_assessment: dict[str, Any]
    correlation: dict[str, Any]
    ranked_hypotheses: tuple[dict[str, Any], ...]
    recommendations: tuple[dict[str, Any], ...]
    audit_verification: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "exam_id": self.exam_id,
            "status": self.status,
            "source_evidence_id": self.source_evidence_id,
            "report": self.report.model_dump(mode="json") if self.report else None,
            "bundle_evidence_id": self.bundle_evidence_id,
            "risk_assessment": self.risk_assessment,
            "correlation": self.correlation,
            "ranked_hypotheses": list(self.ranked_hypotheses),
            "recommendations": list(self.recommendations),
            "audit_verification": self.audit_verification,
        }


class ProductionGhostBrainService:
    """Authenticated, exam-scoped service backed only by M1 production capabilities."""

    def __init__(
        self,
        context: ForensicContext,
        *,
        data_provider: ForensicContextExamDataProvider | None = None,
        evidence_store: M1EvidencePortAdapter | None = None,
        audit_adapter: ForensicContextAuditAdapter | None = None,
    ) -> None:
        # (M3 425fbc0) Fail closed even when constructed directly (not only via make_ghostbrain): only a real M1
        # ForensicContext and the context-bound production adapters are accepted; synthetic or duck-typed
        # substitutes are rejected.
        if not isinstance(context, ForensicContext):
            raise ProductionGhostBrainIntegrationError("A real M1 ForensicContext is required.")
        for dep, cls in ((data_provider, ForensicContextExamDataProvider), (evidence_store, M1EvidencePortAdapter),
                         (audit_adapter, ForensicContextAuditAdapter)):
            if dep is not None and type(dep) is not cls:
                raise ProductionGhostBrainIntegrationError(
                    f"Production requires {cls.__name__}; got {type(dep).__name__}.")
        self._context = context
        if data_provider is not None and not data_provider.matches_context(context):
            raise ProductionGhostBrainIntegrationError("Data provider is bound to another M1 context.")
        if evidence_store is not None and not evidence_store.matches_context(context):
            raise ProductionGhostBrainIntegrationError("Evidence adapter is bound to another M1 context.")
        if audit_adapter is not None and not audit_adapter.matches_context(context):
            raise ProductionGhostBrainIntegrationError("Audit adapter is bound to another M1 context.")
        self.data_provider = data_provider or ForensicContextExamDataProvider(context)
        self.evidence = evidence_store or M1EvidencePortAdapter(context)
        self.audit_adapter = audit_adapter or ForensicContextAuditAdapter(context)
        self.persistence = M1IncidentPersistenceAdapter(context.incidents)
        self.investigator = GhostTraceInvestigator()
        self.gateway = EventGateway()
        self.correlator = CorrelationEngine()
        self.risk_assessor = RiskAssessor()
        self.decision_engine = DecisionEngine()

    def analyze_leak(
        self,
        submission: LeakSubmission,
        *,
        source_evidence_id: str,
        caller: CallerContext,
        actor: Actor,
        grant_id: str | None = None,
    ) -> ProductionAnalysisResult:
        _require_investigator(actor)
        if source_evidence_id is None:
            raise EvidenceInvalid("an M1 evidence ID is required for every production leak submission")
        event = self._ingest_leak_event(submission, caller)
        inputs = self.data_provider.get_forensic_inputs(
            submission.exam_id, actor=actor, grant_id=grant_id
        )
        source = self.evidence.verify_original(submission.exam_id, source_evidence_id)
        audit_status = self.audit_adapter.verify_exam_audit(submission.exam_id, inputs=inputs)
        submission_sha256 = canonical_sha256(submission.model_dump(mode="json"))
        incident_id, _ = self.persistence.open(
            submission.exam_id,
            dedup_key=f"leak:{submission.leak_id}",
            kind="suspected_leak",
            summary=f"Suspected leak {submission.leak_id}",
        )
        existing = self.persistence.get(submission.exam_id, incident_id, actor=actor)
        replay = self._replayed_result(existing, source_evidence_id, submission_sha256)
        if replay:
            return replay

        event_id = event.event_id
        self.evidence.link_incident(submission.exam_id, source_evidence_id, incident_id)
        self.persistence.append(
            submission.exam_id,
            incident_id,
            entry_type="evidence_ref",
            idempotency_key=f"source:{source_evidence_id}",
            body={
                "evidence_id": source_evidence_id,
                "sha256": source.sha256,
                "submission_sha256": submission_sha256,
                "kind": source.kind,
                "verification_status": "intact",
                "purpose": "original leak submission evidence",
            },
        )
        self.persistence.append(
            submission.exam_id,
            incident_id,
            entry_type="timeline",
            idempotency_key=f"event:{event_id}",
            body={"event": event.model_dump(mode="json", exclude={"received_at"})},
        )

        report, bundle = self.investigator.investigate_forensic_details(submission, inputs)
        evidence_bytes = json.dumps(bundle.to_dict(), sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        derived = self.evidence.store_derived(
            submission.exam_id,
            source_evidence_id,
            evidence_bytes,
            incident_id=incident_id,
        )
        self.persistence.append(
            submission.exam_id,
            incident_id,
            entry_type="evidence_ref",
            idempotency_key=f"derived:{derived.evidence_id}",
            body={
                "evidence_id": derived.evidence_id,
                "sha256": derived.sha256,
                "kind": derived.kind,
                "parent_evidence_id": source_evidence_id,
                "verification_status": "stored_by_m1",
                "purpose": "confidential GhostTrace forensic evidence bundle",
            },
        )

        events = [event, *audit_status.events]
        correlation = self.correlator.correlate(
            submission.exam_id,
            events,
            leak_report=report,
            audit_chain_status=audit_status.chain_status,
        )
        risk = self.risk_assessor.assess(
            events=events,
            correlation=correlation,
            leak_report=report,
            exposure_dict=bundle.exposure,
            audit_status=audit_status,
        )
        recommendations = self.decision_engine.recommend(
            incident_id=incident_id,
            events=events,
            assessment=risk,
            leak_report=report,
            audit_status=audit_status,
        )
        ranked = self._rank_hypotheses(report, bundle)
        correlation_dict = self._correlation_dict(correlation)
        recommendations_dict = tuple(item.to_dict() for item in recommendations)
        assessment_dict = risk.to_dict()
        audit_dict = (audit_status.to_bounded_dict() if hasattr(audit_status, "to_bounded_dict")
                      else audit_status.to_dict())
        snapshot_digest = canonical_sha256(
            {
                "report": report.evidence_sha256,
                "source_evidence": source.sha256,
                "audit_snapshot": audit_status.snapshot_sha256,
                "release_snapshot": audit_status.release_snapshot_sha256,
                "risk": assessment_dict,
                "correlation": correlation_dict,
            }
        )
        self.persistence.append(
            submission.exam_id,
            incident_id,
            entry_type="correlation",
            idempotency_key=f"analysis:{snapshot_digest}",
            body={
                "snapshot_sha256": snapshot_digest,
                "leak_id": submission.leak_id,
                "report_id": report.report_id,
                "source_evidence_id": source_evidence_id,
                "bundle_evidence_id": derived.evidence_id,
                "individual_guilt_established": False,
                "correlation": correlation_dict,
                "ranked_hypotheses": list(ranked),
                "audit_verification": audit_dict,
            },
        )
        self.persistence.append(
            submission.exam_id,
            incident_id,
            entry_type="timeline",
            idempotency_key=f"assessment:{snapshot_digest}",
            body={
                "status": "analysis_completed",
                "source_evidence_id": source_evidence_id,
                "submission_sha256": submission_sha256,
                "source_sha256": source.sha256,
                "report_id": report.report_id,
                "bundle_evidence_id": derived.evidence_id,
                "risk_assessment": assessment_dict,
                "snapshot_sha256": snapshot_digest,
            },
        )
        for recommendation in recommendations:
            self.persistence.append(
                submission.exam_id,
                incident_id,
                entry_type="recommendation",
                idempotency_key=f"recommendation:{recommendation.idempotency_key}",
                body=recommendation.to_dict(),
            )
        return ProductionAnalysisResult(
            incident_id=incident_id,
            exam_id=submission.exam_id,
            status="accepted",
            source_evidence_id=source_evidence_id,
            report=report,
            bundle_evidence_id=derived.evidence_id,
            risk_assessment=assessment_dict,
            correlation=correlation_dict,
            ranked_hypotheses=ranked,
            recommendations=recommendations_dict,
            audit_verification=audit_dict,
        )

    def submit_event(
        self,
        raw_event: dict[str, Any],
        *,
        caller: CallerContext,
        actor: Actor,
    ) -> dict[str, Any]:
        _require_investigator(actor)
        event_input = dict(raw_event)
        incident_id = event_input.pop("incident_id", None)
        exam_id = event_input.get("exam_id")
        if not isinstance(exam_id, str) or not exam_id:
            raise ProductionGhostBrainIntegrationError("A valid exam_id is required.")
        self._context.exam_state(exam_id)
        event = self.gateway.ingest(event_input, caller).event
        if incident_id:
            incident = self.persistence.get(exam_id, incident_id, actor=actor)
        else:
            incident_id, _ = self.persistence.open(
                event.exam_id,
                dedup_key=f"event:{event.event_id}",
                kind="security_event",
                summary=f"Security event {event.event_id}",
            )
            incident = self.persistence.get(event.exam_id, incident_id, actor=actor)
        if incident["exam_id"] != event.exam_id:
            raise EvidenceNotFound("incident does not belong to this exam")
        self.persistence.append(
            event.exam_id,
            incident_id,
            entry_type="timeline",
            idempotency_key=f"event:{event.event_id}",
            body={"event": event.model_dump(mode="json", exclude={"received_at"})},
        )
        return {
            "status": "accepted",
            "incident_id": incident_id,
            "event_id": event.event_id,
            "provenance": event.provenance.value,
            "persisted": True,
            "executed": False,
        }

    def create_incident(
        self,
        exam_id: str,
        *,
        dedup_key: str,
        summary: str,
        actor: Actor,
    ) -> dict[str, Any]:
        _require_investigator(actor)
        self._context.exam_state(exam_id)
        incident_id, created = self.persistence.open(
            exam_id,
            dedup_key=dedup_key,
            kind="security_event",
            summary=summary,
        )
        return {"incident_id": incident_id, "exam_id": exam_id, "created": created}

    def list_incidents(self, exam_id: str, *, actor: Actor) -> list[dict[str, Any]]:
        _require_incident_reader(actor)
        self._context.exam_state(exam_id)
        return self.persistence.list(exam_id, actor=actor)

    def get_incident(self, exam_id: str, incident_id: str, *, actor: Actor) -> dict[str, Any]:
        return self.persistence.get(exam_id, incident_id, actor=actor)

    def get_timeline(self, exam_id: str, incident_id: str, *, actor: Actor) -> list[dict[str, Any]]:
        incident = self.persistence.get(exam_id, incident_id, actor=actor)
        return [entry for entry in incident["entries"] if entry["entry_type"] == "timeline"]

    def get_assessments(self, exam_id: str, incident_id: str, *, actor: Actor) -> list[dict[str, Any]]:
        incident = self.persistence.get(exam_id, incident_id, actor=actor)
        return [
            entry["body"]
            for entry in incident["entries"]
            if entry["entry_type"] == "timeline" and entry["body"].get("risk_assessment")
        ]

    def get_ranked_hypotheses(
        self, exam_id: str, incident_id: str, *, actor: Actor
    ) -> list[dict[str, Any]]:
        incident = self.persistence.get(exam_id, incident_id, actor=actor)
        analyses = [
            entry["body"]
            for entry in incident["entries"]
            if entry["entry_type"] == "correlation" and entry["body"].get("ranked_hypotheses") is not None
        ]
        return analyses[-1]["ranked_hypotheses"] if analyses else []

    def get_recommendations(
        self, exam_id: str, incident_id: str, *, actor: Actor
    ) -> list[dict[str, Any]]:
        incident = self.persistence.get(exam_id, incident_id, actor=actor)
        return [entry["body"] for entry in incident["entries"] if entry["entry_type"] == "recommendation"]

    def record_human_review(
        self,
        exam_id: str,
        incident_id: str,
        *,
        decision: str,
        idempotency_key: str,
        reviewer: Actor,
        comment: str = "",
    ) -> tuple[int, bool]:
        _require_incident_reader(reviewer)
        self._context.exam_state(exam_id)
        return self.persistence.append_human_review(
            exam_id,
            incident_id,
            idempotency_key=idempotency_key,
            decision=decision,
            reviewer=reviewer,
            comment=comment,
        )

    def _ingest_leak_event(
        self, submission: LeakSubmission, caller: CallerContext
    ) -> SecurityEvent:
        raw_event = {
            "event_id": f"EV-{submission.leak_id}"[:64],
            "exam_id": submission.exam_id,
            "category": EventCategory.SUSPECTED_LEAK_RECEIVED.value,
            "source_component": caller.caller_id,
            "source_event_id": submission.leak_id,
            "observed_at": submission.received_at,
            "evidence_sha256": canonical_sha256(
                submission.model_dump(mode="json")
            ),
            "payload": {"item_count": len(submission.items), "leak_id": submission.leak_id},
        }
        return self.gateway.ingest(raw_event, caller).event

    @staticmethod
    def _rank_hypotheses(report: LeakReport, bundle: Any) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "paper_id": attribution.paper_id,
                "ranking_score": attribution_score(attribution),
                "score_kind": attribution.score_kind.value,
                "calibration_status": (attribution.heuristic_score.calibration_status
                                       if attribution.heuristic_score is not None else "calibrated"),
                "supporting_evidence": list(bundle.supporting_evidence),
                "conflicting_evidence": list(bundle.conflicting_evidence),
                "competing_explanations": list(bundle.competing_explanations),
                "individual_guilt_established": False,
            }
            for attribution in sorted(
                report.paper_attributions,
                key=lambda item: (-attribution_score(item), item.paper_id),
            )
        )

    @staticmethod
    def _correlation_dict(result: CorrelationResult) -> dict[str, Any]:
        return {
            "exam_id": result.exam_id,
            "signals": [
                {
                    "signal_id": signal.signal_id,
                    "strength_class": signal.strength_class.value,
                    "reason": signal.reason,
                    "event_ids": list(signal.event_ids),
                    "centre_id": signal.centre_id,
                    "paper_id": signal.paper_id,
                }
                for signal in result.signals
            ],
            "competing_hypotheses": list(result.competing_hypotheses),
            "conflicting_findings": list(result.conflicting_findings),
            "missing_evidence": list(result.missing_evidence),
            "individual_guilt_established": False,
        }

    @staticmethod
    def _replayed_result(
        incident: dict[str, Any], source_evidence_id: str, submission_sha256: str
    ) -> ProductionAnalysisResult | None:
        for entry in reversed(incident["entries"]):
            body = entry["body"]
            if (
                entry["entry_type"] == "timeline"
                and body.get("status") == "analysis_completed"
                and body.get("source_evidence_id") == source_evidence_id
            ):
                if body.get("submission_sha256") != submission_sha256:
                    raise EvidenceInvalid(
                        "A replayed source evidence ID cannot be paired with different submission content."
                    )
                correlation_entry = next(
                    (
                        candidate["body"]
                        for candidate in reversed(incident["entries"])
                        if candidate["entry_type"] == "correlation"
                        and candidate["body"].get("snapshot_sha256") == body.get("snapshot_sha256")
                    ),
                    None,
                )
                if correlation_entry is None:
                    raise ProductionGhostBrainIntegrationError(
                        "Persisted assessment is incomplete; refusing to re-run external effects."
                    )
                recommendations = tuple(
                    candidate["body"]
                    for candidate in incident["entries"]
                    if candidate["entry_type"] == "recommendation"
                )
                return ProductionAnalysisResult(
                    incident_id=incident["incident_id"],
                    exam_id=incident["exam_id"],
                    status="replayed",
                    source_evidence_id=source_evidence_id,
                    report=None,
                    bundle_evidence_id=body.get("bundle_evidence_id"),
                    risk_assessment=body["risk_assessment"],
                    correlation=correlation_entry["correlation"],
                    ranked_hypotheses=tuple(correlation_entry["ranked_hypotheses"]),
                    recommendations=recommendations,
                    audit_verification=correlation_entry["audit_verification"],
                )
        return None
