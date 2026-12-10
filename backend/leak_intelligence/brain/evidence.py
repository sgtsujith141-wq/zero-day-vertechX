"""Chain-of-custody evidence records and storage adapters."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from backend.leak_intelligence.ingestion import EvidenceRecord


class EvidenceStorageError(RuntimeError):
    """Raised when evidence storage is unconfigured or fails integrity checks."""


@dataclass
class ChainOfCustodyRecord:
    evidence_id: str
    original_sha256: str
    evidence_type: str
    provenance: str
    received_at: str
    storage_ref: str
    storage_mode: str  # "synthetic_local" | "encrypted_production"
    incident_ids: list[str] = field(default_factory=list)
    integrity_status: str = "hash_recorded_unauthenticated"
    processing_history: list[str] = field(default_factory=list)


@runtime_checkable
class EvidenceStoreAdapter(Protocol):
    def store(self, record: EvidenceRecord, *, provenance: str, incident_id: str) -> ChainOfCustodyRecord:
        ...


class FailClosedProductionEvidenceStore:
    """Fails closed for production-sensitive evidence until Member 1 encryption is wired."""

    def store(self, record: EvidenceRecord, *, provenance: str, incident_id: str) -> ChainOfCustodyRecord:
        raise EvidenceStorageError(
            "Production evidence storage requires Member 1 encrypted storage adapter; failing closed."
        )


class LocalSyntheticEvidenceStore:
    """Local synthetic-only evidence store (never overwrites original evidence)."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def store(self, record: EvidenceRecord, *, provenance: str, incident_id: str) -> ChainOfCustodyRecord:
        safe_id = "".join(c for c in record.evidence_id if c.isalnum() or c in "-_")
        target = self.base_dir / f"{safe_id}_{record.evidence_sha256[:12]}.json"
        if not target.exists():
            payload = {
                "evidence_id": record.evidence_id,
                "original_sha256": record.evidence_sha256,
                "evidence_format": record.evidence_format.value,
                "provenance": provenance,
                "received_at": record.ingested_at,
                "storage_mode": "synthetic_local",
                "item_count": len(record.items),
            }
            target.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
        return ChainOfCustodyRecord(
            evidence_id=record.evidence_id,
            original_sha256=record.evidence_sha256,
            evidence_type=record.evidence_format.value,
            provenance=provenance,
            received_at=record.ingested_at,
            storage_ref=str(target),
            storage_mode="synthetic_local",
            incident_ids=[incident_id],
            integrity_status="synthetic_hash_recorded",
            processing_history=[f"stored:{record.ingested_at}"],
        )
