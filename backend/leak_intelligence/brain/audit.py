"""Read-only audit log and checkpoint adapter for GhostBrain."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence, runtime_checkable

from backend.core.interfaces import AuditLog
from backend.schemas.models import AuditEvent

from .events import ProvenanceStatus, SecurityEvent, from_audit_event


@runtime_checkable
class CheckpointVerifier(Protocol):
    def verify_checkpoint(self, exam_id: str) -> bool:
        ...


@dataclass(frozen=True)
class AuditVerificationStatus:
    chain_status: str  # "chain_verified" | "chain_invalid" | "verification_unavailable"
    checkpoint_status: str  # "checkpoint_verified" | "checkpoint_unavailable"
    events_trusted: bool
    notes: tuple[str, ...]


class ReadOnlyAuditAdapter:
    """Inspects Member 1's AuditLog without reimplementing cryptography."""

    def __init__(
        self,
        audit_log: AuditLog | None = None,
        checkpoint_verifier: CheckpointVerifier | None = None,
    ) -> None:
        self._audit_log = audit_log
        self._checkpoint = checkpoint_verifier

    def verify_exam_audit(self, exam_id: str) -> AuditVerificationStatus:
        notes: list[str] = [
            "An internally consistent hash chain does not prove all actions were recorded."
        ]
        if self._audit_log is None:
            chain_status = "verification_unavailable"
            events_trusted = False
        else:
            try:
                ok = bool(self._audit_log.verify_chain(exam_id))
                chain_status = "chain_verified" if ok else "chain_invalid"
                events_trusted = ok
                if not ok:
                    notes.append("Audit chain verification failed; affected audit records marked untrusted.")
            except Exception as exc:
                chain_status = "verification_unavailable"
                events_trusted = False
                notes.append(f"Audit verification error: {type(exc).__name__}")

        if self._checkpoint is None:
            cp_status = "checkpoint_unavailable"
        else:
            try:
                cp_ok = bool(self._checkpoint.verify_checkpoint(exam_id))
                cp_status = "checkpoint_verified" if cp_ok else "checkpoint_unavailable"
            except Exception:
                cp_status = "checkpoint_unavailable"

        return AuditVerificationStatus(
            chain_status=chain_status,
            checkpoint_status=cp_status,
            events_trusted=events_trusted,
            notes=tuple(notes),
        )

    def adapt_events(
        self,
        audit_events: Sequence[AuditEvent],
        status: AuditVerificationStatus,
    ) -> list[SecurityEvent]:
        prov = (
            ProvenanceStatus.VERIFIED_INTERNAL
            if status.events_trusted
            else ProvenanceStatus.UNVERIFIED_EXTERNAL
        )
        return [from_audit_event(ae, provenance=prov) for ae in audit_events]
