"""Incident persistence for GhostBrain (M1 storage, M3 logic). Append-only and idempotent.

GhostBrain may create incidents and append entries (evidence references, correlations, timeline
items, recommendations). It cannot change or delete anything, and it cannot act: every
recommendation is stored with ``requires_human_authorization=True, executed=False``. Human review
entries can only be written by an authenticated human role (admin/investigator), and recording a
review does NOT execute any operational action — those stay behind M1's separately
authenticated admin endpoints.
"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from typing import Callable

from backend.forensics.vault import INCIDENT_ID_RE, Actor, EvidenceForbidden, EvidenceInvalid, EvidenceNotFound
from backend.integrity.audit import utc_now

ENTRY_TYPES = frozenset({"evidence_ref", "correlation", "timeline", "recommendation", "human_review", "note"})
WRITE_ROLES = frozenset({"investigator", "ghostbrain"})
HUMAN_ROLES = frozenset({"investigator", "admin"})
READ_ROLES = frozenset({"investigator", "admin", "ghostbrain"})
# Operational actions GhostBrain may RECOMMEND but never trigger.
OPERATIONAL_ACTIONS = frozenset({"cancel_exam", "revoke_centre_credential", "alter_assignment",
                                 "override_trustee_authorization", "bypass_time_lock", "penalize_individual",
                                 "reissue_paper", "suspend_centre"})
_FORBIDDEN_KEYS = ("token_b64", "token_text", "share", "private", "secret", "password", "pin", "correct_option")
MAX_BODY = 64 * 1024
KEY_RE = re.compile(r"^[A-Za-z0-9:._-]{1,128}$")


def _check_body(body: dict) -> str:
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if any(b in str(k).lower() for b in _FORBIDDEN_KEYS):
                    raise EvidenceInvalid(f"field {k!r} is not allowed in incident records (possible secret)")
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(body)
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    if len(text) > MAX_BODY:
        raise EvidenceInvalid("incident entry too large")
    return text


class IncidentStore:
    def __init__(self, conn: sqlite3.Connection, *, audit: Callable[[str, dict], object] | None = None):
        self.conn = conn
        self._audit = audit

    def _auth(self, actor: Actor, roles: frozenset, what: str) -> None:
        if actor.role not in roles:
            raise EvidenceForbidden(f"role {actor.role!r} may not {what}")

    def open_incident(self, exam_id: str, *, dedup_key: str, kind: str, summary: str, actor: Actor) -> tuple[str, bool]:
        """Idempotent: the same (exam_id, dedup_key) always returns the same incident id."""
        self._auth(actor, WRITE_ROLES, "create incidents")
        if not KEY_RE.match(dedup_key) or not KEY_RE.match(kind):
            raise EvidenceInvalid("dedup_key/kind must be short identifiers")
        r = self.conn.execute("SELECT incident_id FROM forensic_incidents WHERE exam_id=? AND dedup_key=?",
                              (exam_id, dedup_key)).fetchone()
        if r:
            return r[0], False
        iid = "INC-" + secrets.token_hex(8)
        self.conn.execute("INSERT INTO forensic_incidents VALUES (?,?,?,?,?,?,?)",
                          (iid, exam_id, dedup_key, kind, summary[:500], str(actor), utc_now()))
        self.conn.commit()
        if self._audit:
            self._audit(exam_id, {"incident_op": "open", "incident_id": iid, "kind": kind, "actor_role": actor.role})
        return iid, True

    def _incident(self, exam_id: str, incident_id: str) -> sqlite3.Row:
        if not INCIDENT_ID_RE.match(incident_id or ""):
            raise EvidenceInvalid("invalid incident id")
        r = self.conn.execute("SELECT * FROM forensic_incidents WHERE incident_id=? AND exam_id=?",
                              (incident_id, exam_id)).fetchone()
        if r is None:
            raise EvidenceNotFound("no such incident in this exam")
        return r

    def append(self, exam_id: str, incident_id: str, *, entry_type: str, idempotency_key: str, body: dict,
               actor: Actor) -> tuple[int, bool]:
        if entry_type not in ENTRY_TYPES:
            raise EvidenceInvalid("unknown entry type")
        self._auth(actor, HUMAN_ROLES if entry_type == "human_review" else WRITE_ROLES, f"append {entry_type}")
        if not KEY_RE.match(idempotency_key):
            raise EvidenceInvalid("invalid idempotency key")
        self._incident(exam_id, incident_id)
        body = dict(body)
        if entry_type == "recommendation":
            # Recommendations are advice only; nothing here can execute them.
            body["requires_human_authorization"] = True
            body["executed"] = False
            body.setdefault("interpretation", "evidence-based hypothesis, not a finding of guilt")
        if entry_type == "human_review":
            if body.get("decision") not in ("accepted", "rejected", "needs_more_evidence"):
                raise EvidenceInvalid("human_review.decision must be accepted|rejected|needs_more_evidence")
            body["operational_action_executed"] = False
        text = _check_body(body)
        existing = self.conn.execute("SELECT id, body_json FROM forensic_incident_entries WHERE incident_id=? AND "
                                     "idempotency_key=?", (incident_id, idempotency_key)).fetchone()
        if existing:
            if existing[1] != text:
                raise EvidenceInvalid("idempotency key reused with different content")
            return existing[0], False
        cur = self.conn.execute("INSERT INTO forensic_incident_entries(incident_id, exam_id, entry_type, "
                                "idempotency_key, body_json, actor, at) VALUES (?,?,?,?,?,?,?)",
                                (incident_id, exam_id, entry_type, idempotency_key, text, str(actor), utc_now()))
        self.conn.commit()
        if self._audit:
            self._audit(exam_id, {"incident_op": f"append_{entry_type}", "incident_id": incident_id,
                                  "actor_role": actor.role})
        return cur.lastrowid, True

    def get(self, exam_id: str, incident_id: str, actor: Actor) -> dict:
        self._auth(actor, READ_ROLES, "read incidents")
        r = self._incident(exam_id, incident_id)
        entries = [{"id": e[0], "entry_type": e[1], "idempotency_key": e[2], "body": json.loads(e[3]),
                    "actor": e[4], "at": e[5]} for e in self.conn.execute(
            "SELECT id, entry_type, idempotency_key, body_json, actor, at FROM forensic_incident_entries "
            "WHERE incident_id=? ORDER BY id", (incident_id,))]
        evidence = [x[0] for x in self.conn.execute(
            "SELECT evidence_id FROM evidence_incidents WHERE incident_id=? AND exam_id=?", (incident_id, exam_id))]
        return {"incident_id": r["incident_id"], "exam_id": exam_id, "kind": r["kind"], "summary": r["summary"],
                "dedup_key": r["dedup_key"], "created_by": r["created_by"], "created_at": r["created_at"],
                "evidence_ids": evidence, "entries": entries}

    def list(self, exam_id: str, actor: Actor) -> list[dict]:
        self._auth(actor, READ_ROLES, "read incidents")
        cols = ("incident_id", "kind", "summary", "created_by", "created_at")
        return [dict(zip(cols, r)) for r in self.conn.execute(
            "SELECT incident_id, kind, summary, created_by, created_at FROM forensic_incidents WHERE exam_id=? "
            "ORDER BY created_at", (exam_id,))]
