"""JEE-style local examination server (centre tier).

Central authority -> THIS server -> candidate terminals on an isolated LAN.

* Pre-staged: verified bundle + centre credential (never the time factor).
* Release: offline (token via SMS/QR/manual) or online (signed request to central).
* The decrypted paper lives ONLY in process memory; responses are Cache-Control:
  no-store. This reduces intentional plaintext persistence; it does not protect
  against a compromised OS, swap, screenshots or memory dumps.
* Candidate sessions, responses and a signed local audit chain persist in a local
  SQLite file so a restart / connectivity loss does not lose candidate work
  (the paper itself must be re-released after a restart: re-enter the token).
* Responses are stored separately from paper content and mapped back to the
  ORIGINAL option labels even when options are shuffled per candidate.

    python -m offline_client serve --bundle B --credential C --data-dir D [--central-url U]
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.core.system import centre_request_message, CENTRE_REQUEST_LABEL
from backend.integrity.audit import ChainWriter
from backend.schemas.models import AuditAction, AuditEvent, DistributedPaper, ReleaseToken
from backend.schemas.token_codec import to_base64
from backend.security.package import package_sha256
from backend.security.primitives import b64e, ed25519_public_from_private, ed25519_sign

from .edge import CentreCredential, EdgeError, release_locally, token_fingerprint, verify_bundle

ORDER_DEPENDENT = re.compile(r"\b(all|none|both|neither) of (the )?(above|these)\b|\bboth\b|\bneither\b", re.I)
NO_STORE = {"Cache-Control": "no-store, max-age=0", "Pragma": "no-cache"}


class TokenIn(BaseModel):
    token_b64: str = Field(max_length=256)
    channel: str = Field(default="manual", pattern=r"^(manual|sms|qr)$")


class LoginIn(BaseModel):
    candidate_id: str = Field(max_length=64)
    pin: str = Field(pattern=r"^\d{6}$")


class AnswerIn(BaseModel):
    question_id: str = Field(pattern=r"^Q\d{4}$")
    display_label: str | None = Field(default=None, pattern=r"^[ABCD]$")


class ConnectivityIn(BaseModel):
    online: bool


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def signed_centre_headers(cred: CentreCredential, action: str, exam_id: str) -> dict:
    nonce = secrets.token_hex(12)
    issued = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sig = ed25519_sign(cred.ed25519_private, CENTRE_REQUEST_LABEL,
                       centre_request_message(action, exam_id, cred.centre_id, nonce, issued))
    return {"X-Centre-Id": cred.centre_id, "X-Centre-Nonce": nonce, "X-Centre-Issued-At": issued,
            "X-Centre-Signature": b64e(sig)}


def create_local_app(bundle_path: Path, credential_path: Path, data_dir: Path, *, central_url: str | None = None,
                     central_client: httpx.Client | None = None, sync_interval_s: float = 600.0) -> FastAPI:
    bundle = json.loads(Path(bundle_path).read_text())
    vb = verify_bundle(bundle)  # fail fast if staging is invalid
    cred = CentreCredential.load(credential_path)
    if cred.centre_id != vb.centre_id:
        raise EdgeError("credential does not belong to this bundle's centre")
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(data_dir / "local.sqlite3"), check_same_thread=False)
    # Operator credential for centre-staff functions (release, export, connectivity, audit, sync).
    # Generated once, 0600, never logged; candidates authenticate with their own PIN/session.
    op_path = data_dir / "operator_token"
    if not op_path.exists():
        fd = os.open(op_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(secrets.token_urlsafe(32))
    operator_token = op_path.read_text().strip()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS audit_local (sequence INTEGER PRIMARY KEY, event_sha256 TEXT NOT NULL,
            body_json TEXT NOT NULL, synced INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sessions (session_id TEXT PRIMARY KEY, candidate_id TEXT UNIQUE NOT NULL,
            seed_hex TEXT NOT NULL, created_at TEXT NOT NULL, submitted_at TEXT);
        CREATE TABLE IF NOT EXISTS responses (session_id TEXT NOT NULL, question_id TEXT NOT NULL,
            original_label TEXT, saved_at TEXT NOT NULL, PRIMARY KEY (session_id, question_id));
        CREATE TABLE IF NOT EXISTS release_state (id INTEGER PRIMARY KEY CHECK (id = 1), released_at TEXT,
            channel TEXT, token_fingerprint TEXT, paper_id TEXT);
    """)
    db.commit()
    ed_pub = ed25519_public_from_private(cred.ed25519_private)

    def persist(ev: AuditEvent) -> None:
        db.execute("INSERT INTO audit_local VALUES (?,?,?,0)", (ev.sequence, ev.event_sha256, ev.model_dump_json()))
        db.commit()

    head = db.execute("SELECT sequence, event_sha256 FROM audit_local ORDER BY sequence DESC LIMIT 1").fetchone()
    log = ChainWriter("centre", vb.centre_id, cred.ed25519_private, ed_pub, (head[0], head[1]) if head else None, persist)
    http = central_client or (httpx.Client(base_url=central_url, timeout=5.0) if central_url else None)
    state = {"paper": None, "online": http is not None}
    roster = {r["candidate_id"]: r for r in vb.roster}

    def audit(action, **details):
        return log.append(vb.exam_id, action, centre_id=vb.centre_id, details=details)

    def do_sync() -> dict:
        if http is None or not state["online"]:
            return {"synced": 0, "status": "offline"}
        rows = db.execute("SELECT sequence, body_json FROM audit_local WHERE synced=0 ORDER BY sequence").fetchall()
        if not rows:
            return {"synced": 0, "status": "up_to_date"}
        # send from the first unsynced event; central ingest is idempotent for already-known events
        events = [json.loads(r[1]) for r in rows]
        try:
            r = http.post(f"/api/v1/exams/{vb.exam_id}/audit/sync", json={"events": events},
                          headers=signed_centre_headers(cred, "audit_sync", vb.exam_id))
        except httpx.HTTPError as exc:
            state["online"] = False
            return {"synced": 0, "status": f"unreachable: {type(exc).__name__}"}
        if r.status_code != 200:
            return {"synced": 0, "status": f"rejected {r.status_code}"}
        res = r.json()
        if res.get("rejected", 0) == 0 and res.get("conflicts", 0) == 0:
            db.executemany("UPDATE audit_local SET synced=1 WHERE sequence=?", [(x[0],) for x in rows])
            db.commit()
        return {"synced": res.get("accepted", 0) + res.get("duplicates", 0), "status": "ok", "central": res}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        audit(AuditAction.PACKAGE_DISTRIBUTED, stage="local_server_started", bundle_verified=True)
        task = None
        if http is not None and sync_interval_s > 0:
            async def loop():
                while True:
                    await asyncio.sleep(sync_interval_s)
                    await asyncio.to_thread(do_sync)
            task = asyncio.create_task(loop())
        yield
        if task:
            task.cancel()
        state["paper"] = None  # drop plaintext

    app = FastAPI(title=f"Ghost Paper local exam server {vb.centre_id}", lifespan=lifespan)
    app.state.operator_token_path = op_path

    def operator(x_operator_token: str | None = Header(default=None)) -> None:
        if not x_operator_token or not hmac.compare_digest(x_operator_token, operator_token):
            audit(AuditAction.AUTH_REJECTED, stage="local_operator")
            raise HTTPException(401, "operator authentication required")

    @app.middleware("http")
    async def no_store(request: Request, call_next):
        resp = await call_next(request)
        for k, v in NO_STORE.items():
            resp.headers[k] = v
        return resp

    def _paper() -> DistributedPaper:
        if state["paper"] is None:
            raise HTTPException(409, "paper not released at this centre yet")
        return state["paper"]

    def _accept(paper: DistributedPaper, channel: str, fp: str, token_text: str) -> dict:
        raw_sha = hashlib.sha256(base64.b64decode(token_text.strip(), validate=True)).hexdigest()
        state["paper"] = paper
        db.execute("INSERT INTO release_state VALUES (1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                   "released_at=excluded.released_at, channel=excluded.channel, "
                   "token_fingerprint=excluded.token_fingerprint, paper_id=excluded.paper_id",
                   (_now(), channel, fp, paper.paper_id))
        db.commit()
        # Non-secret correlation fields (decrypt-evidence/v1, D031). token_raw_sha256 is a hash of a
        # >=640-bit-entropy token; it lets central match the issued token without ever seeing it here.
        ctx = vb.package.context
        audit(AuditAction.PACKAGE_DECRYPTED, evidence_schema="decrypt-evidence/v1", channel=channel,
              paper_id=paper.paper_id, questions=len(paper.questions), package_id=ctx.package_id,
              package_sha256=package_sha256(vb.package), merkle_root=vb.commitment.merkle_root_sha256,
              release_at=ctx.release_at, token_raw_sha256=raw_sha)
        return {"released": True, "paper_id": paper.paper_id, "questions": len(paper.questions), "channel": channel}

    @app.get("/local/v1/status")
    def status() -> dict:
        rs = db.execute("SELECT released_at, channel, paper_id FROM release_state WHERE id=1").fetchone()
        unsynced = db.execute("SELECT COUNT(*) FROM audit_local WHERE synced=0").fetchone()[0]
        return {"exam_id": vb.exam_id, "centre_id": vb.centre_id, "bundle_verified": True,
                "release_at": vb.package.context.release_at, "paper_in_memory": state["paper"] is not None,
                "previously_released": {"at": rs[0], "channel": rs[1], "paper_id": rs[2]} if rs else None,
                "connectivity": "online" if state["online"] else "offline", "unsynced_audit_events": unsynced,
                "merkle_root": vb.commitment.merkle_root_sha256,
                "sessions": db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]}

    @app.post("/local/v1/release", dependencies=[Depends(operator)])
    def release_offline(body: TokenIn):
        fp = token_fingerprint(body.token_b64)
        try:
            paper = release_locally(vb, cred, body.token_b64)
        except EdgeError as exc:
            audit(AuditAction.INVALID_TOKEN, channel=body.channel, token_fingerprint=fp, reason=str(exc)[:80])
            return JSONResponse(status_code=403, content={"detail": str(exc), "code": "token_rejected"})
        return _accept(paper, body.channel, fp, body.token_b64)

    @app.post("/local/v1/release/online", dependencies=[Depends(operator)])
    def release_online():
        if http is None or not state["online"]:
            raise HTTPException(503, "no connectivity to central authority; use the offline token")
        try:
            r = http.post(f"/api/v1/exams/{vb.exam_id}/release/{vb.centre_id}",
                          headers=signed_centre_headers(cred, "release", vb.exam_id))
        except httpx.HTTPError as exc:
            state["online"] = False
            audit(AuditAction.CONNECTIVITY_CHANGED, online=False, reason=type(exc).__name__)
            raise HTTPException(503, "central authority unreachable; use the offline token")
        if r.status_code != 200:
            return JSONResponse(status_code=r.status_code, content=r.json())
        token_b64 = to_base64(ReleaseToken.model_validate(r.json()["token"]))
        try:
            paper = release_locally(vb, cred, token_b64, channel="online")
        except EdgeError as exc:
            audit(AuditAction.INVALID_TOKEN, channel="online", reason=str(exc)[:80])
            return JSONResponse(status_code=403, content={"detail": str(exc), "code": "token_rejected"})
        return _accept(paper, "online", token_fingerprint(token_b64), token_b64)

    @app.post("/local/v1/sessions")
    def login(body: LoginIn):
        entry = roster.get(body.candidate_id)
        ok = False
        if entry is not None:
            digest = hashlib.scrypt(body.pin.encode(), salt=bytes.fromhex(entry["salt_hex"]), n=2**12, r=8, p=1).hex()
            ok = hmac.compare_digest(digest, entry["pin_scrypt_hex"])
        if not ok:
            audit(AuditAction.AUTH_REJECTED, stage="candidate_login")
            raise HTTPException(403, "invalid admit card credentials")
        row = db.execute("SELECT session_id FROM sessions WHERE candidate_id=?", (body.candidate_id,)).fetchone()
        if row:  # session recovery (e.g. terminal failure): same session, same order
            audit(AuditAction.CANDIDATE_SESSION, event="resumed", candidate_id=body.candidate_id)
            return {"session_id": row[0], "resumed": True}
        sid = secrets.token_urlsafe(16)
        db.execute("INSERT INTO sessions VALUES (?,?,?,?,NULL)", (sid, body.candidate_id, secrets.token_hex(16), _now()))
        db.commit()
        audit(AuditAction.CANDIDATE_SESSION, event="started", candidate_id=body.candidate_id)
        return {"session_id": sid, "resumed": False}

    def _session(sid: str):
        row = db.execute("SELECT candidate_id, seed_hex, submitted_at FROM sessions WHERE session_id=?", (sid,)).fetchone()
        if row is None:
            raise HTTPException(404, "unknown session")
        return row

    def _view(seed_hex: str, paper: DistributedPaper) -> list[dict]:
        rng = random.Random(int(seed_hex, 16))
        qs = list(paper.questions)
        rng.shuffle(qs)
        out = []
        for q in qs:
            opts = list(q.options)
            if not any(ORDER_DEPENDENT.search(o.text) for o in opts):
                rng.shuffle(opts)
            out.append({"question_id": q.question_id, "topic_id": q.topic_id, "stem": q.stem,
                        "options": [{"display_label": "ABCD"[i], "text": o.text, "_orig": o.label.value}
                                    for i, o in enumerate(opts)]})
        return out

    @app.get("/local/v1/sessions/{sid}/paper")
    def paper_view(sid: str):
        cand, seed, _ = _session(sid)
        view = _view(seed, _paper())
        answered = {r[0] for r in db.execute("SELECT question_id FROM responses WHERE session_id=?", (sid,))}
        for q in view:
            q["answered"] = q["question_id"] in answered
            for o in q["options"]:
                o.pop("_orig")
        return {"candidate_id": cand, "questions": view, "marks_per_question": 1}

    @app.put("/local/v1/sessions/{sid}/responses")
    def save_answer(sid: str, body: AnswerIn):
        cand, seed, submitted = _session(sid)
        if submitted:
            raise HTTPException(409, "already submitted")
        view = {q["question_id"]: q for q in _view(seed, _paper())}
        q = view.get(body.question_id)
        if q is None:
            raise HTTPException(404, "question not in this paper")
        orig = None
        if body.display_label:
            orig = next(o["_orig"] for o in q["options"] if o["display_label"] == body.display_label)
        db.execute("INSERT INTO responses VALUES (?,?,?,?) ON CONFLICT(session_id, question_id) DO UPDATE SET "
                   "original_label=excluded.original_label, saved_at=excluded.saved_at",
                   (sid, body.question_id, orig, _now()))
        db.commit()
        audit(AuditAction.CANDIDATE_RESPONSE, candidate_id=cand, question_id=body.question_id,
              answered=orig is not None)
        return {"saved": True}

    @app.post("/local/v1/sessions/{sid}/submit")
    def submit(sid: str):
        cand, _, submitted = _session(sid)
        if not submitted:
            db.execute("UPDATE sessions SET submitted_at=? WHERE session_id=?", (_now(), sid))
            db.commit()
            n = db.execute("SELECT COUNT(*) FROM responses WHERE session_id=? AND original_label IS NOT NULL",
                           (sid,)).fetchone()[0]
            audit(AuditAction.CANDIDATE_SESSION, event="submitted", candidate_id=cand, answered=n)
        return {"submitted": True}

    @app.get("/local/v1/responses", dependencies=[Depends(operator)])
    def responses_export():
        """Candidate responses only (original labels) — no paper content."""
        rows = db.execute("SELECT s.candidate_id, r.question_id, r.original_label FROM responses r "
                          "JOIN sessions s USING(session_id) ORDER BY s.candidate_id, r.question_id").fetchall()
        return {"exam_id": vb.exam_id, "centre_id": vb.centre_id,
                "responses": [{"candidate_id": a, "question_id": b, "label": c} for a, b, c in rows]}

    @app.post("/local/v1/connectivity", dependencies=[Depends(operator)])
    def connectivity(body: ConnectivityIn):
        state["online"] = body.online and http is not None
        audit(AuditAction.CONNECTIVITY_CHANGED, online=state["online"])
        return {"online": state["online"]}

    @app.get("/local/v1/audit", dependencies=[Depends(operator)])
    def local_audit():
        return {"events": [json.loads(r[0]) for r in db.execute("SELECT body_json FROM audit_local ORDER BY sequence")]}

    @app.post("/local/v1/sync", dependencies=[Depends(operator)])
    def sync():
        return do_sync()

    app.state.sync = do_sync
    app.state.bundle = vb
    return app
