"""M1-owned forensic read models (version FORENSIC_SCHEMA_VERSION).

These are NOT part of the shared contract set in backend/schemas/models.py (v1.1.0 is
unchanged). They are produced by M1 services and consumed read-only by M3 (GhostTrace /
GhostBrain) and M4. Every status is computed from verified data at read time.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.models import AuditEvent

FORENSIC_SCHEMA_VERSION = "forensic-1.0.0"


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ----------------------------------------------------------------- statuses
class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    INVALID = "invalid"          # cryptographic check failed (modified, forged, broken link, gap)
    UNVERIFIED = "unverified"    # could not be checked (e.g. no trusted key, chain not verifiable)


class CheckpointStatus(str, Enum):
    VERIFIED = "verified"              # every retained checkpoint matches the stored chain
    MISMATCH = "mismatch"              # chain truncated or rewritten relative to a checkpoint
    UNAVAILABLE = "checkpoint_unavailable"  # no checkpoint retained for this chain (not evidence of tampering)


class ChainAnchorStatus(str, Enum):
    VERIFIED = "verified"
    MISMATCH = "mismatch"
    UNAVAILABLE = "blockchain_unavailable"  # node unreachable — NOT evidence of tampering
    NOT_ANCHORED = "not_anchored"           # checkpoints exist but none were anchored
    NOT_CONFIGURED = "not_configured"


class SyncStatus(str, Enum):
    LOCAL = "local"                    # chain written by the central authority itself
    SYNCED = "synced"
    PENDING = "synchronization_pending"  # centre was issued a token but no decryption event has arrived
    NO_EVENTS = "no_events"


class ReleaseStage(str, Enum):
    ASSIGNED = "assigned"
    DISTRIBUTED = "distributed"
    TOKEN_ISSUED = "token_issued"                  # superseded by the two below once a token exists
    DECRYPTION_UNCONFIRMED = "decryption_unconfirmed"
    DECRYPTION_CONFIRMED = "decryption_confirmed"
    SESSION_STARTED = "candidate_session_started"


class ConfirmationStatus(str, Enum):
    CONFIRMED = "confirmed"        # a verified, context-matching centre-signed PACKAGE_DECRYPTED event
    UNCONFIRMED = "unconfirmed"    # no such event received (offline centres stay here until sync)
    REJECTED = "rejected"          # decryption events exist but none passed validation


class ContextBinding(str, Enum):
    FULL = "full"            # decrypt-evidence/v1 event: package id/hash, root, T, token hash all matched
    PAPER_ONLY = "paper_only"  # legacy event (pre-v1 fields): only paper_id could be matched
    NONE = "none"


# ----------------------------------------------------------------- audit
class CheckpointCheck(_M):
    chain_id: str
    sequence: int
    head_sha256: str
    created_at: str
    tx_hash: str | None
    local_status: CheckpointStatus
    anchor_status: ChainAnchorStatus
    detail: str | None = None


class ChainVerification(_M):
    chain_id: str
    actor_type: str | None
    signer_key_id: str | None
    length: int
    head_sha256: str
    chain_status: VerificationStatus
    errors: list[str]
    sequence_gaps: list[int]
    conflicts: int
    checkpoint_status: CheckpointStatus
    anchor_status: ChainAnchorStatus
    sync_status: SyncStatus
    checkpoints: list[CheckpointCheck]


class VerifiedEvent(_M):
    event: AuditEvent
    status: VerificationStatus
    signature_valid: bool | None
    chain_status: VerificationStatus
    reason: str | None = None


class AuditConflict(_M):
    chain_id: str
    sequence: int
    event_id: str | None
    received_sha256: str
    existing_sha256: str
    reason: str
    received_at: str


class AuditSnapshot(_M):
    schema_version: str = FORENSIC_SCHEMA_VERSION
    exam_id: str
    taken_at: str
    snapshot_sha256: str = Field(description="Stable reference for idempotent downstream processing")
    exam_state: str
    chains: list[ChainVerification]
    events: list[VerifiedEvent]
    conflicts: list[AuditConflict]
    notes: list[str]


# ----------------------------------------------------------------- release evidence
class DecryptionCheck(_M):
    event_id: str
    event_sha256: str
    passed: bool
    failures: list[str]
    context_binding: ContextBinding


class ReleaseEvidence(_M):
    exam_id: str
    centre_id: str
    paper_id: str | None
    package_id: str | None
    package_sha256: str | None
    assignment_leaf_sha256: str | None
    assignment_root_sha256: str | None
    stage: ReleaseStage
    assigned: bool
    distributed: bool
    token_issued: bool
    release_channels: list[str]
    authorized_release_at: str | None
    token_issued_at: str | None
    confirmation_status: ConfirmationStatus
    decryption_reported_at: str | None = Field(None, description="centre's local clock (untrusted)")
    decryption_received_at: str | None = Field(None, description="central receipt time")
    decryption_channel: str | None
    event_id: str | None
    event_sha256: str | None
    signer_id: str | None
    signer_key_id: str | None
    signature_status: VerificationStatus | None
    audit_chain_status: VerificationStatus | None
    checkpoint_status: CheckpointStatus | None
    context_binding: ContextBinding
    session_started: bool
    session_started_reported_at: str | None
    evidence_sources: list[str]
    checks: list[DecryptionCheck]
    anomalies: list[str]


class ReleaseEvidenceReport(_M):
    schema_version: str = FORENSIC_SCHEMA_VERSION
    exam_id: str
    taken_at: str
    snapshot_sha256: str
    exam_state: str
    authorized_release_at: str | None
    counts: dict[str, int]
    records: list[ReleaseEvidence]
    limitations: list[str]
