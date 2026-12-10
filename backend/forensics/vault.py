"""GhostEvidence — M1 encrypted evidence vault (D033).

* AES-256-GCM, per-item key = HKDF-SHA256(master_k, salt=evidence_id, info=domain("evidence-item-key")).
  The master key is DEDICATED to evidence (never a package key), versioned, and stored at
  ``<data_dir>/evidence/vault_key.json`` (0600, git-ignored); never in SQLite and never given to M3.
* Random 96-bit nonce per item (also UNIQUE in the DB); AAD binds exam_id, evidence_id, sha256,
  media type, size, kind, parent and key version.
* Ciphertext is written once to ``blobs/<generated storage_id>.bin`` (O_EXCL); user filenames are
  metadata only and never touch the filesystem. Metadata rows are immutable (SQLite triggers).
* Every operation — including denied ones — is recorded in ``evidence_custody`` and in the signed
  central audit chain (FORENSIC_EVIDENCE). Plaintext is never written to disk by this module.

This vault does NOT provide encryption at rest for the rest of the central database.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.integrity.audit import utc_now
from backend.schemas.canonical import canonical_json
from backend.security.primitives import CryptoError, aes_gcm_decrypt, aes_gcm_encrypt, b64d, b64e, domain, hkdf_sha256

EVIDENCE_ID_RE = re.compile(r"^EVD-[0-9a-f]{32}$")
INCIDENT_ID_RE = re.compile(r"^INC-[0-9A-Za-z_-]{4,60}$")
EXAM_ID_RE = re.compile(r"^EX-[A-Za-z0-9_-]{1,60}$")
STORE_ROLES = frozenset({"investigator", "admin", "ghostbrain"})
READ_META_ROLES = frozenset({"investigator", "admin", "ghostbrain"})
READ_CONTENT_ROLES = frozenset({"investigator"})
LINK_ROLES = frozenset({"investigator", "ghostbrain"})
KINDS = frozenset({"original", "derived:text", "derived:artifact"})


class EvidenceError(Exception):
    status = 400
    code = "evidence_error"


class EvidenceNotFound(EvidenceError):
    status, code = 404, "evidence_not_found"


class EvidenceForbidden(EvidenceError):
    status, code = 403, "evidence_forbidden"


class EvidenceInvalid(EvidenceError):
    status, code = 422, "evidence_invalid"


class EvidenceTooLarge(EvidenceError):
    status, code = 413, "evidence_too_large"


@dataclass(frozen=True)
class Actor:
    role: str
    actor_id: str

    def __str__(self) -> str:
        return f"{self.role}:{self.actor_id}"


@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    exam_id: str
    kind: str
    parent_evidence_id: str | None
    sha256: str
    media_type: str
    declared_media_type: str | None
    original_size: int
    original_name: str | None
    collected_at: str
    submitted_by: str
    key_version: int
    incident_ids: tuple[str, ...]
    custody_entries: int

    def as_dict(self) -> dict:
        d = dict(self.__dict__)
        d["incident_ids"] = list(self.incident_ids)
        return d


def sniff_media_type(data: bytes) -> str:
    """Content-based type detection (extensions / declared MIME types are never trusted)."""
    head = data[:1024]
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    try:
        data.decode("utf-8")
        return "text/plain; charset=utf-8"
    except UnicodeDecodeError:
        return "application/octet-stream"


def _safe_name(name: str | None) -> str | None:
    if name is None:
        return None
    if (len(name) > 200 or "/" in name or "\\" in name or "\x00" in name or name in (".", "..")
            or name.startswith("..") or any(ord(c) < 32 for c in name)):
        raise EvidenceInvalid("original_name must be a plain file name (no paths)")
    return name


class EvidenceVault:
    def __init__(self, conn: sqlite3.Connection, root: Path, *, audit: Callable[..., object] | None = None,
                 max_bytes: int = 10 * 1024 * 1024):
        self.conn = conn
        self.root = Path(root)
        self.blobs = self.root / "blobs"
        self.blobs.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        self._audit = audit  # callable(exam_id, details) -> AuditEvent | None
        self.max_bytes = max_bytes
        self._keys, self.key_version = self._load_keys(self.root / "vault_key.json")

    # ------------------------------------------------------------------ keys
    @staticmethod
    def _load_keys(path: Path) -> tuple[dict[int, bytes], int]:
        if not path.exists():
            data = {"purpose": "ghost-paper evidence vault (NOT a package key)", "current": 1,
                    "keys": {"1": b64e(secrets.token_bytes(32))}}
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump(data, fh)
        data = json.loads(path.read_text())
        keys = {int(k): b64d(v, expected_len=32) for k, v in data["keys"].items()}
        return keys, int(data["current"])

    def __repr__(self) -> str:  # never print key material
        return f"EvidenceVault(root={self.root!s}, key_version={self.key_version})"

    def _item_key(self, version: int, evidence_id: str) -> bytes:
        master = self._keys.get(version)
        if master is None:
            raise EvidenceInvalid(f"evidence key version {version} unavailable")
        return hkdf_sha256(master, salt=evidence_id.encode(), info=domain("evidence-item-key"))

    @staticmethod
    def _aad(**meta) -> bytes:
        return domain("evidence-aad") + canonical_json(meta)

    # ------------------------------------------------------------------ custody / authz
    def _custody(self, exam_id: str, evidence_id: str | None, op: str, actor: Actor, outcome: str,
                 detail: str | None = None) -> None:
        ev_id = None
        if self._audit is not None:
            ev = self._audit(exam_id, {"evidence_op": op, "evidence_id": evidence_id or "-", "actor_role": actor.role,
                                       "outcome": outcome, "note": (detail or "")[:80]})
            ev_id = getattr(ev, "event_id", None)
        self.conn.execute("INSERT INTO evidence_custody(evidence_id, exam_id, operation, actor, outcome, detail, at, "
                          "audit_event_id) VALUES (?,?,?,?,?,?,?,?)",
                          (evidence_id, exam_id, op, str(actor), outcome, (detail or "")[:200], utc_now(), ev_id))
        self.conn.commit()

    def _authorize(self, exam_id: str, evidence_id: str | None, op: str, actor: Actor, roles: frozenset) -> None:
        if not EXAM_ID_RE.match(exam_id or ""):
            raise EvidenceInvalid("invalid exam id")
        if evidence_id is not None and not EVIDENCE_ID_RE.match(evidence_id):
            raise EvidenceInvalid("invalid evidence id")
        if actor.role not in roles:
            self._custody(exam_id, evidence_id, op, actor, "denied", "role not permitted")
            raise EvidenceForbidden(f"role {actor.role!r} may not {op}")

    def _row(self, exam_id: str, evidence_id: str, op: str, actor: Actor) -> sqlite3.Row:
        r = self.conn.execute("SELECT * FROM evidence_items WHERE evidence_id=? AND exam_id=?",
                              (evidence_id, exam_id)).fetchone()
        if r is None:  # same answer whether it does not exist or belongs to another exam
            self._custody(exam_id, evidence_id, op, actor, "denied", "not found in this exam")
            raise EvidenceNotFound("no such evidence in this exam")
        return r

    # ------------------------------------------------------------------ operations
    def store(self, exam_id: str, data: bytes, actor: Actor, *, declared_media_type: str | None = None,
              original_name: str | None = None, incident_id: str | None = None, kind: str = "original",
              parent_evidence_id: str | None = None) -> EvidenceRecord:
        self._authorize(exam_id, None, "store", actor, STORE_ROLES)
        if kind not in KINDS:
            raise EvidenceInvalid("unknown evidence kind")
        if kind != "original" and parent_evidence_id is None:
            raise EvidenceInvalid("derived evidence needs parent_evidence_id")
        if parent_evidence_id is not None:
            self._authorize(exam_id, parent_evidence_id, "store", actor, STORE_ROLES)
            self._row(exam_id, parent_evidence_id, "store", actor)
        if incident_id is not None and not INCIDENT_ID_RE.match(incident_id):
            raise EvidenceInvalid("invalid incident id")
        if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
            raise EvidenceInvalid("empty evidence")
        if len(data) > self.max_bytes:
            self._custody(exam_id, None, "store", actor, "rejected", f"size {len(data)} > {self.max_bytes}")
            raise EvidenceTooLarge(f"evidence exceeds {self.max_bytes} bytes")
        name = _safe_name(original_name)
        data = bytes(data)
        evidence_id = "EVD-" + secrets.token_hex(16)
        storage_id = secrets.token_hex(16)
        sha = hashlib.sha256(data).hexdigest()
        media = sniff_media_type(data)
        meta = {"evidence_id": evidence_id, "exam_id": exam_id, "sha256": sha, "media_type": media,
                "size": len(data), "kind": kind, "parent": parent_evidence_id, "key_version": self.key_version}
        aad = self._aad(**meta)
        nonce, ct = aes_gcm_encrypt(self._item_key(self.key_version, evidence_id), data, aad)
        path = self.blobs / f"{storage_id}.bin"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # never overwrite
        with os.fdopen(fd, "wb") as fh:
            fh.write(ct)
        now = utc_now()
        self.conn.execute("INSERT INTO evidence_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (evidence_id, exam_id, kind, parent_evidence_id, sha, media, declared_media_type, len(data),
                           name, now, str(actor), self.key_version, storage_id, b64e(nonce),
                           hashlib.sha256(aad).hexdigest()))
        self.conn.commit()
        self._custody(exam_id, evidence_id, "store", actor, "ok", f"{kind} {media} {len(data)}B sha256={sha[:16]}")
        if incident_id:
            self.link_incident(exam_id, evidence_id, incident_id, actor)
        return self.metadata(exam_id, evidence_id, actor, _log=False)

    def metadata(self, exam_id: str, evidence_id: str, actor: Actor, *, _log: bool = True) -> EvidenceRecord:
        self._authorize(exam_id, evidence_id, "metadata", actor, READ_META_ROLES)
        r = self._row(exam_id, evidence_id, "metadata", actor)
        incidents = tuple(x[0] for x in self.conn.execute(
            "SELECT incident_id FROM evidence_incidents WHERE evidence_id=? ORDER BY linked_at", (evidence_id,)))
        n = self.conn.execute("SELECT COUNT(*) FROM evidence_custody WHERE evidence_id=?", (evidence_id,)).fetchone()[0]
        if _log:
            self._custody(exam_id, evidence_id, "metadata", actor, "ok")
        return EvidenceRecord(r["evidence_id"], r["exam_id"], r["kind"], r["parent_evidence_id"], r["sha256"],
                              r["media_type"], r["declared_media_type"], r["original_size"], r["original_name"],
                              r["collected_at"], r["submitted_by"], r["key_version"], incidents, n)

    def list(self, exam_id: str, actor: Actor) -> list[EvidenceRecord]:
        self._authorize(exam_id, None, "list", actor, READ_META_ROLES)
        ids = [r[0] for r in self.conn.execute(
            "SELECT evidence_id FROM evidence_items WHERE exam_id=? ORDER BY collected_at, evidence_id", (exam_id,))]
        self._custody(exam_id, None, "list", actor, "ok", f"{len(ids)} items")
        return [self.metadata(exam_id, i, actor, _log=False) for i in ids]

    def _decrypt(self, r: sqlite3.Row) -> bytes:
        path = self.blobs / f"{r['storage_id']}.bin"
        if not re.fullmatch(r"[0-9a-f]{32}", r["storage_id"]) or path.parent != self.blobs:
            raise EvidenceInvalid("corrupt storage reference")
        try:
            ct = path.read_bytes()
        except FileNotFoundError as exc:
            raise CryptoError("ciphertext missing") from exc
        aad = self._aad(evidence_id=r["evidence_id"], exam_id=r["exam_id"], sha256=r["sha256"],
                        media_type=r["media_type"], size=r["original_size"], kind=r["kind"],
                        parent=r["parent_evidence_id"], key_version=r["key_version"])
        if hashlib.sha256(aad).hexdigest() != r["aad_sha256"]:
            raise CryptoError("metadata does not match encryption context")
        pt = aes_gcm_decrypt(self._item_key(r["key_version"], r["evidence_id"]),
                             b64d(r["nonce_b64"], expected_len=12), ct, aad)
        if hashlib.sha256(pt).hexdigest() != r["sha256"] or len(pt) != r["original_size"]:
            raise CryptoError("content hash mismatch")
        return pt

    def retrieve(self, exam_id: str, evidence_id: str, actor: Actor, *, purpose: str) -> bytes:
        """Original bytes, investigators only, with a stated purpose. Returned in memory only."""
        self._authorize(exam_id, evidence_id, "retrieve", actor, READ_CONTENT_ROLES)
        if not purpose or len(purpose.strip()) < 4:
            self._custody(exam_id, evidence_id, "retrieve", actor, "denied", "purpose required")
            raise EvidenceInvalid("a purpose is required to retrieve original evidence")
        r = self._row(exam_id, evidence_id, "retrieve", actor)
        try:
            pt = self._decrypt(r)
        except CryptoError as exc:
            self._custody(exam_id, evidence_id, "retrieve", actor, "integrity_failure", str(exc))
            raise EvidenceInvalid(f"evidence integrity check failed: {exc}") from exc
        self._custody(exam_id, evidence_id, "retrieve", actor, "ok", f"purpose: {purpose.strip()[:150]}")
        return pt

    def verify(self, exam_id: str, evidence_id: str, actor: Actor) -> dict:
        self._authorize(exam_id, evidence_id, "verify", actor, READ_META_ROLES)
        r = self._row(exam_id, evidence_id, "verify", actor)
        try:
            pt = self._decrypt(r)
            del pt
            status, detail = "intact", None
        except (CryptoError, EvidenceInvalid) as exc:
            status, detail = "integrity_failure", str(exc)
        self._custody(exam_id, evidence_id, "verify", actor, status, detail)
        return {"evidence_id": evidence_id, "exam_id": exam_id, "sha256": r["sha256"], "integrity_status": status,
                "detail": detail, "key_version": r["key_version"], "verified_at": utc_now()}

    def link_incident(self, exam_id: str, evidence_id: str, incident_id: str, actor: Actor) -> None:
        self._authorize(exam_id, evidence_id, "link_incident", actor, LINK_ROLES | {"admin"})
        if not INCIDENT_ID_RE.match(incident_id or ""):
            raise EvidenceInvalid("invalid incident id")
        self._row(exam_id, evidence_id, "link_incident", actor)
        self.conn.execute("INSERT OR IGNORE INTO evidence_incidents VALUES (?,?,?,?,?)",
                          (evidence_id, incident_id, exam_id, utc_now(), str(actor)))
        self.conn.commit()
        self._custody(exam_id, evidence_id, "link_incident", actor, "ok", incident_id)

    def custody(self, exam_id: str, evidence_id: str, actor: Actor) -> list[dict]:
        self._authorize(exam_id, evidence_id, "custody", actor, READ_META_ROLES)
        self._row(exam_id, evidence_id, "custody", actor)
        cols = ("id", "operation", "actor", "outcome", "detail", "at", "audit_event_id")
        rows = [dict(zip(cols, r)) for r in self.conn.execute(
            "SELECT id, operation, actor, outcome, detail, at, audit_event_id FROM evidence_custody "
            "WHERE evidence_id=? AND exam_id=? ORDER BY id", (evidence_id, exam_id))]
        self._custody(exam_id, evidence_id, "custody", actor, "ok")
        return rows
