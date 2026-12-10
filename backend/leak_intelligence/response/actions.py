"""Action lifecycle, classification, and durable persistence for GhostResponse."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

from backend.leak_intelligence.brain.storage import GhostBrainStorage

RESPONSE_POLICY_VERSION = "response-policy-v1.0.0"


class ResponseActionState(str, Enum):
    PROPOSED = "PROPOSED"
    VALIDATING = "VALIDATING"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTING = "EXECUTING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class ActionTier(str, Enum):
    LOW_RISK_AUTONOMOUS = "low_risk_autonomous"
    CONDITIONAL_SECURITY = "conditional_security"
    HIGH_IMPACT = "high_impact"


ALLOWED_ACTION_TRANSITIONS: dict[ResponseActionState, frozenset[ResponseActionState]] = {
    ResponseActionState.PROPOSED: frozenset({
        ResponseActionState.VALIDATING,
        ResponseActionState.CANCELLED,
        ResponseActionState.EXPIRED,
    }),
    ResponseActionState.VALIDATING: frozenset({
        ResponseActionState.APPROVAL_REQUIRED,
        ResponseActionState.APPROVED,
        ResponseActionState.BLOCKED,
        ResponseActionState.REJECTED,
        ResponseActionState.CANCELLED,
        ResponseActionState.EXPIRED,
    }),
    ResponseActionState.APPROVAL_REQUIRED: frozenset({
        ResponseActionState.APPROVED,
        ResponseActionState.REJECTED,
        ResponseActionState.EXPIRED,
        ResponseActionState.CANCELLED,
        ResponseActionState.BLOCKED,
    }),
    ResponseActionState.APPROVED: frozenset({
        ResponseActionState.EXECUTING,
        ResponseActionState.BLOCKED,
        ResponseActionState.EXPIRED,
        ResponseActionState.CANCELLED,
    }),
    ResponseActionState.EXECUTING: frozenset({
        ResponseActionState.SUCCEEDED,
        ResponseActionState.FAILED,
        ResponseActionState.BLOCKED,
    }),
    ResponseActionState.FAILED: frozenset({
        ResponseActionState.EXECUTING,
        ResponseActionState.SUCCEEDED,
        ResponseActionState.BLOCKED,
        ResponseActionState.CANCELLED,
        ResponseActionState.EXPIRED,
    }),
    ResponseActionState.BLOCKED: frozenset({
        ResponseActionState.VALIDATING,
        ResponseActionState.APPROVAL_REQUIRED,
        ResponseActionState.CANCELLED,
    }),
    ResponseActionState.SUCCEEDED: frozenset(),
    ResponseActionState.REJECTED: frozenset(),
    ResponseActionState.EXPIRED: frozenset(),
    ResponseActionState.CANCELLED: frozenset(),
}


class InvalidActionTransitionError(ValueError):
    """Raised on an illegal response action state transition."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_expiry_iso(hours: int = 24) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class ResponseActionRecord:
    action_id: str
    incident_id: str
    exam_id: str
    action_type: str
    action_tier: ActionTier
    target_refs: tuple[str, ...]
    policy_version: str
    assessment_version: int
    supporting_evidence_refs: tuple[str, ...]
    authorization_required: str
    preconditions: tuple[str, ...]
    idempotency_key: str
    created_at: str
    expires_at: str
    state: ResponseActionState = ResponseActionState.PROPOSED
    attempts: int = 0
    max_retries: int = 3
    execution_mode: str = "unexecuted"  # "unexecuted" | "simulated" | "production"
    execution_uncertain: bool = False
    receipt: dict[str, Any] | None = None
    initiator_id: str = "ghostresponse"
    assignment_commitment: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["action_tier"] = self.action_tier.value
        d["state"] = self.state.value
        d["target_refs"] = list(self.target_refs)
        d["supporting_evidence_refs"] = list(self.supporting_evidence_refs)
        d["preconditions"] = list(self.preconditions)
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResponseActionRecord":
        return cls(
            action_id=data["action_id"],
            incident_id=data["incident_id"],
            exam_id=data["exam_id"],
            action_type=data["action_type"],
            action_tier=ActionTier(data["action_tier"]),
            target_refs=tuple(data.get("target_refs", ())),
            policy_version=data["policy_version"],
            assessment_version=int(data["assessment_version"]),
            supporting_evidence_refs=tuple(data.get("supporting_evidence_refs", ())),
            authorization_required=data["authorization_required"],
            preconditions=tuple(data.get("preconditions", ())),
            idempotency_key=data["idempotency_key"],
            created_at=data["created_at"],
            expires_at=data["expires_at"],
            state=ResponseActionState(data["state"]),
            attempts=int(data.get("attempts", 0)),
            max_retries=int(data.get("max_retries", 3)),
            execution_mode=data.get("execution_mode", "unexecuted"),
            execution_uncertain=bool(data.get("execution_uncertain", False)),
            receipt=data.get("receipt"),
            initiator_id=data.get("initiator_id", "ghostresponse"),
            assignment_commitment=data.get("assignment_commitment"),
            history=list(data.get("history", [])),
        )


class ResponseStore:
    """Durable SQLite persistence for response actions and append-only history."""

    def __init__(self, storage: GhostBrainStorage) -> None:
        self._lock: threading.RLock = storage._lock
        self._conn: sqlite3.Connection = storage._conn
        with self._lock:
            if not hasattr(storage, "_response_active_actions"):
                storage._response_active_actions = set()
                storage._response_active_actions_lock = threading.RLock()
                storage._response_execution_lock = threading.RLock()
            self._active_actions: set[str] = storage._response_active_actions
            self._active_actions_lock: threading.RLock = storage._response_active_actions_lock
            self.execution_lock: threading.RLock = storage._response_execution_lock
        self._init_tables()

    def mark_execution_active(self, action_id: str) -> None:
        with self._active_actions_lock:
            self._active_actions.add(action_id)

    def clear_execution_active(self, action_id: str) -> None:
        with self._active_actions_lock:
            self._active_actions.discard(action_id)

    def is_execution_active(self, action_id: str) -> bool:
        with self._active_actions_lock:
            return action_id in self._active_actions

    def _init_tables(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS response_actions (
                    action_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    exam_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    state TEXT NOT NULL,
                    action_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS response_action_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_id TEXT NOT NULL REFERENCES response_actions(action_id),
                    from_state TEXT,
                    to_state TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS used_approvals (
                    approval_id TEXT PRIMARY KEY,
                    action_id TEXT NOT NULL,
                    used_at TEXT NOT NULL
                );
                """
            )

    def create_action(self, record: ResponseActionRecord, *, reason: str = "proposed") -> bool:
        """Persist new action idempotently. Returns True if created, False if duplicate."""
        now = utc_now_iso()
        record.history.append({"from_state": None, "to_state": record.state.value, "reason": reason, "timestamp": now})
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT action_id FROM response_actions WHERE idempotency_key = ?",
                (record.idempotency_key,),
            ).fetchone()
            if existing is not None:
                return False
            self._conn.execute(
                """
                INSERT INTO response_actions (action_id, incident_id, exam_id, idempotency_key, state, action_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.action_id,
                    record.incident_id,
                    record.exam_id,
                    record.idempotency_key,
                    record.state.value,
                    json.dumps(record.to_dict(), sort_keys=True),
                ),
            )
            self._conn.execute(
                """
                INSERT INTO response_action_history (action_id, from_state, to_state, reason, timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record.action_id, None, record.state.value, reason, now),
            )
            return True

    def get_action(self, action_id: str) -> ResponseActionRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT action_json FROM response_actions WHERE action_id = ?",
                (action_id,),
            ).fetchone()
            if row is None:
                return None
            return ResponseActionRecord.from_dict(json.loads(row["action_json"]))

    def list_actions(self, *, incident_id: str | None = None, state: ResponseActionState | None = None) -> list[ResponseActionRecord]:
        with self._lock:
            query = "SELECT action_json FROM response_actions WHERE 1=1"
            params: list[Any] = []
            if incident_id:
                query += " AND incident_id = ?"
                params.append(incident_id)
            if state:
                query += " AND state = ?"
                params.append(state.value)
            query += " ORDER BY action_id ASC"
            rows = self._conn.execute(query, params).fetchall()
            return [ResponseActionRecord.from_dict(json.loads(r["action_json"])) for r in rows]

    def transition(
        self,
        action_id: str,
        to_state: ResponseActionState,
        *,
        reason: str,
        increment_attempt: bool = False,
        execution_mode: str | None = None,
        execution_uncertain: bool | None = None,
        receipt: dict[str, Any] | None = None,
    ) -> ResponseActionRecord:
        now = utc_now_iso()
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT action_json FROM response_actions WHERE action_id = ?",
                (action_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown action_id: {action_id}")
            rec = ResponseActionRecord.from_dict(json.loads(row["action_json"]))
            if to_state not in ALLOWED_ACTION_TRANSITIONS[rec.state]:
                raise InvalidActionTransitionError(
                    f"Cannot transition action {action_id} from {rec.state.value} to {to_state.value}."
                )
            from_state = rec.state.value
            rec.state = to_state
            if increment_attempt:
                rec.attempts += 1
            if execution_mode is not None:
                rec.execution_mode = execution_mode
            if execution_uncertain is not None:
                rec.execution_uncertain = execution_uncertain
            if receipt is not None:
                rec.receipt = receipt
            rec.history.append({
                "from_state": from_state,
                "to_state": to_state.value,
                "reason": reason,
                "timestamp": now,
            })
            self._conn.execute(
                "UPDATE response_actions SET state = ?, action_json = ? WHERE action_id = ?",
                (to_state.value, json.dumps(rec.to_dict(), sort_keys=True), action_id),
            )
            self._conn.execute(
                """
                INSERT INTO response_action_history (action_id, from_state, to_state, reason, timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
                (action_id, from_state, to_state.value, reason, now),
            )
            return rec

    def mark_approval_used(self, approval_id: str, action_id: str) -> bool:
        """Atomically record approval_id usage; returns False if already used (replay)."""
        now = utc_now_iso()
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT approval_id FROM used_approvals WHERE approval_id = ?",
                (approval_id,),
            ).fetchone()
            if existing is not None:
                return False
            self._conn.execute(
                "INSERT INTO used_approvals (approval_id, action_id, used_at) VALUES (?, ?, ?)",
                (approval_id, action_id, now),
            )
            return True
