"""GhostLedger audit: signed, hash-chained events; one chain per actor.

event_sha256 = SHA-256(domain("audit-event") || canonical(body))
  body = AuditEvent fields minus {event_sha256, signature_b64, received_at}
signature    = Ed25519(actor key, "audit-event", bytes.fromhex(event_sha256))

Guarantees and limits:
  * Modification, reordering, insertion and forged events are detected.
  * Truncation (dropping the newest events) and wholesale rewriting by a
    compromised signer are detectable ONLY against an independently retained
    checkpoint (central store, blockchain anchor). Hash chaining alone does not
    prevent either.
  * `timestamp` is the actor's local clock (untrusted); `received_at` is the
    central receipt time and is not covered by the actor's signature.
Never put keys, shares, tokens or question content in `details`.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from backend.schemas.canonical import canonical_json, canonical_sha256
from backend.schemas.models import AuditAction, AuditEvent
from backend.security.primitives import CryptoError, b64d, b64e, ct_equal, domain, ed25519_sign, ed25519_verify, key_id

GENESIS = "0" * 64
LABEL = "audit-event"
_FORBIDDEN_DETAIL_KEYS = ("token_b64", "token_text", "share", "private", "secret", "stem", "correct_option", "pin", "password")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def event_hash(ev: AuditEvent | dict) -> str:
    d = ev.model_dump(mode="json") if isinstance(ev, AuditEvent) else dict(ev)
    for k in ("event_sha256", "signature_b64", "received_at"):
        d.pop(k, None)
    return hashlib.sha256(domain(LABEL) + canonical_json(d)).hexdigest()


def _check_details(details: dict) -> None:
    for k in details:
        if any(bad in k.lower() for bad in _FORBIDDEN_DETAIL_KEYS):
            raise ValueError(f"audit detail key {k!r} is not allowed (possible secret)")


class ChainWriter:
    """Appends signed events to one actor's chain. `persist` stores each event durably."""

    def __init__(self, actor_type: str, actor_id: str, signing_private: bytes, signing_public: bytes,
                 head: tuple[int, str] | None, persist: Callable[[AuditEvent], None]):
        self.actor_type, self.actor_id = actor_type, actor_id
        self._priv, self._pub = signing_private, signing_public
        self.next_seq, self.head = (head[0] + 1, head[1]) if head else (0, GENESIS)
        self._persist = persist
        # API handlers run in a thread pool: sequence allocation + persist must be atomic, or two concurrent
        # requests take the same sequence number (UNIQUE(chain_id, sequence) -> HTTP 500). Found in Phase 1.
        self._lock = threading.RLock()

    def append(self, exam_id: str, action: AuditAction | str, *, centre_id: str | None = None,
               subject_ids: list[str] | None = None, details: dict | None = None,
               timestamp: str | None = None) -> AuditEvent:
        details = details or {}
        _check_details(details)
        with self._lock:
            return self._append_locked(exam_id, action, centre_id, subject_ids, details, timestamp)

    def _append_locked(self, exam_id: str, action: AuditAction | str, centre_id: str | None,
                       subject_ids: list[str] | None, details: dict, timestamp: str | None) -> AuditEvent:
        body = {
            "schema_version": AuditEvent.model_fields["schema_version"].default,
            "event_id": f"EV-{uuid.uuid4().hex[:20]}",
            "sequence": self.next_seq,
            "timestamp": timestamp or utc_now(),
            "exam_id": exam_id,
            "centre_id": centre_id,
            "actor_type": self.actor_type,
            "actor_id": self.actor_id,
            "action": AuditAction(action).value,
            "subject_ids": subject_ids or [],
            "details": details,
            "payload_sha256": canonical_sha256({"subject_ids": subject_ids or [], "details": details}),
            "prev_event_sha256": self.head,
            "signer_key_id": key_id(self._pub),
        }
        h = event_hash(body)
        sig = ed25519_sign(self._priv, LABEL, bytes.fromhex(h))
        ev = AuditEvent.model_validate({**body, "event_sha256": h, "signature_b64": b64e(sig)})
        self._persist(ev)
        self.next_seq += 1
        self.head = h
        return ev


@dataclass
class ChainReport:
    ok: bool
    length: int
    head: str
    errors: list[str] = field(default_factory=list)


def verify_event(ev: AuditEvent, public: bytes) -> None:
    if not ct_equal(event_hash(ev), ev.event_sha256):
        raise CryptoError(f"event {ev.sequence}: hash mismatch (modified)")
    if ev.signature_b64 is None:
        raise CryptoError(f"event {ev.sequence}: unsigned")
    ed25519_verify(public, LABEL, bytes.fromhex(ev.event_sha256), b64d(ev.signature_b64, expected_len=64))
    if ev.payload_sha256 != canonical_sha256({"subject_ids": ev.subject_ids, "details": ev.details}):
        raise CryptoError(f"event {ev.sequence}: payload hash mismatch")


def verify_chain(events: list[AuditEvent], public: bytes, *, checkpoint: tuple[int, str] | None = None) -> ChainReport:
    errors, prev = [], GENESIS
    for expected_seq, ev in enumerate(events):
        if ev.sequence != expected_seq:
            errors.append(f"sequence gap/reorder at position {expected_seq} (found {ev.sequence})")
            break
        if not ct_equal(ev.prev_event_sha256, prev):
            errors.append(f"event {ev.sequence}: broken link (reordered, inserted or removed)")
        try:
            verify_event(ev, public)
        except CryptoError as exc:
            errors.append(str(exc))
        prev = ev.event_sha256
    if checkpoint is not None:
        seq, head = checkpoint
        if len(events) <= seq:
            errors.append(f"chain truncated: checkpoint at sequence {seq}, chain length {len(events)}")
        elif not ct_equal(events[seq].event_sha256, head):
            errors.append(f"chain rewritten: event {seq} differs from checkpoint")
    return ChainReport(ok=not errors, length=len(events), head=prev, errors=errors)


# --------------------------------------------------------------------------- central store


@dataclass
class SyncResult:
    accepted: int = 0
    duplicates: int = 0
    conflicts: int = 0
    rejected: int = 0
    errors: list[str] = field(default_factory=list)


class AuditStore:
    """Central append-only store (SQLite table audit_events, UPDATE/DELETE blocked by triggers)."""

    def __init__(self, conn: sqlite3.Connection, key_lookup: Callable[[str], bytes | None]):
        self.conn = conn
        self._key_lookup = key_lookup  # actor_id -> trusted Ed25519 public key

    def head(self, chain_id: str) -> tuple[int, str] | None:
        r = self.conn.execute("SELECT sequence, event_sha256 FROM audit_events WHERE chain_id=? "
                              "ORDER BY sequence DESC LIMIT 1", (chain_id,)).fetchone()
        return (r[0], r[1]) if r else None

    def _insert(self, ev: AuditEvent, received_at: str) -> None:
        ev = ev.model_copy(update={"received_at": received_at})
        self.conn.execute("INSERT INTO audit_events VALUES (?,?,?,?,?,?,?,?)",
                          (ev.actor_id, ev.sequence, ev.exam_id, ev.event_id, ev.event_sha256,
                           ev.prev_event_sha256, ev.model_dump_json(), received_at))

    def persist_local(self, ev: AuditEvent) -> None:
        self._insert(ev, utc_now())
        self.conn.commit()

    def writer(self, actor_type: str, actor_id: str, private: bytes, public: bytes) -> ChainWriter:
        return ChainWriter(actor_type, actor_id, private, public, self.head(actor_id), self.persist_local)

    def events(self, chain_id: str | None = None, exam_id: str | None = None, limit: int = 10_000) -> list[AuditEvent]:
        q, args = "SELECT body_json FROM audit_events WHERE 1=1", []
        if chain_id:
            q += " AND chain_id=?"
            args.append(chain_id)
        if exam_id:
            q += " AND exam_id=?"
            args.append(exam_id)
        q += " ORDER BY chain_id, sequence LIMIT ?"
        args.append(limit)
        return [AuditEvent.model_validate_json(r[0]) for r in self.conn.execute(q, args)]

    def chains(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT chain_id FROM audit_events ORDER BY chain_id")]

    def verify(self, chain_id: str) -> ChainReport:
        pub = self._key_lookup(chain_id)
        if pub is None:
            return ChainReport(False, 0, GENESIS, [f"no trusted key for {chain_id}"])
        cp = self.conn.execute("SELECT sequence, head_sha256 FROM audit_checkpoints WHERE chain_id=? "
                               "ORDER BY sequence DESC LIMIT 1", (chain_id,)).fetchone()
        return verify_chain(self.events(chain_id), pub, checkpoint=(cp[0], cp[1]) if cp else None)

    def ingest(self, events: list[AuditEvent]) -> SyncResult:
        """Idempotent sync of a remote (centre) chain. Rejects gaps, forgeries and forks."""
        res = SyncResult()
        now = utc_now()
        for ev in sorted(events, key=lambda e: (e.actor_id, e.sequence)):
            pub = self._key_lookup(ev.actor_id)
            if pub is None:
                res.rejected += 1
                res.errors.append(f"{ev.actor_id}: unknown actor")
                continue
            try:
                verify_event(ev, pub)
            except CryptoError as exc:
                res.rejected += 1
                res.errors.append(f"{ev.actor_id}#{ev.sequence}: {exc}")
                continue
            existing = self.conn.execute("SELECT event_sha256 FROM audit_events WHERE chain_id=? AND sequence=?",
                                         (ev.actor_id, ev.sequence)).fetchone()
            if existing:
                if existing[0] == ev.event_sha256:
                    res.duplicates += 1
                else:
                    res.conflicts += 1
                    self.conn.execute("INSERT INTO audit_conflicts(chain_id, sequence, event_id, received_sha256, "
                                      "existing_sha256, reason, received_at) VALUES (?,?,?,?,?,?,?)",
                                      (ev.actor_id, ev.sequence, ev.event_id, ev.event_sha256, existing[0],
                                       "conflicting chain (fork)", now))
                    res.errors.append(f"{ev.actor_id}#{ev.sequence}: conflicting event (fork)")
                continue
            head = self.head(ev.actor_id)
            exp_seq, exp_prev = (head[0] + 1, head[1]) if head else (0, GENESIS)
            if ev.sequence != exp_seq or not ct_equal(ev.prev_event_sha256, exp_prev):
                res.rejected += 1
                res.errors.append(f"{ev.actor_id}#{ev.sequence}: gap or broken link (expected seq {exp_seq})")
                continue
            self._insert(ev, now)
            res.accepted += 1
        self.conn.commit()
        return res

    def checkpoint(self, chain_id: str, tx_hash: str | None = None,
                   at: tuple[int, str] | None = None) -> tuple[int, str] | None:
        head = at or self.head(chain_id)
        if head is None:
            return None
        self.conn.execute("INSERT OR IGNORE INTO audit_checkpoints VALUES (?,?,?,?,?)",
                          (chain_id, head[0], head[1], utc_now(), tx_hash))
        self.conn.commit()
        return head

    def checkpoints(self, chain_id: str | None = None) -> list[dict]:
        q = "SELECT chain_id, sequence, head_sha256, created_at, tx_hash FROM audit_checkpoints"
        rows = self.conn.execute(q + (" WHERE chain_id=?" if chain_id else "") + " ORDER BY chain_id, sequence",
                                 (chain_id,) if chain_id else ())
        return [dict(zip(("chain_id", "sequence", "head_sha256", "created_at", "tx_hash"), r)) for r in rows]


def checkpoint_digest(chain_id: str, sequence: int, head: str) -> str:
    """32-byte value anchored on-chain for an audit checkpoint."""
    return hashlib.sha256(domain("audit-checkpoint") + canonical_json(
        {"chain_id": chain_id, "sequence": sequence, "head": head})).hexdigest()


def dumps_events(events: list[AuditEvent]) -> str:
    return json.dumps([e.model_dump(mode="json") for e in events])
