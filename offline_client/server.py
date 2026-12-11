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
    python -m offline_client serve --credential C --data-dir D --exam EX --central-url U   # before distribution

Staging (final full-stack integration): the server can start with only the centre credential, so the
superintendent signs the blind A/B/C selection locally before assignment freeze. The bundle is then fetched
over the (TLS) LAN with a centre-signed request (`POST /local/v1/bundle:fetch`) or imported from removable
media (`POST /local/v1/bundle:import`). Either way it is verified offline against the authority key pinned at
provisioning before it is accepted and persisted.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import random
import re
import secrets
import sqlite3
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.core.system import centre_request_message, CENTRE_REQUEST_LABEL
from backend.integrity.audit import ChainWriter
from backend.schemas.models import AuditAction, AuditEvent, DistributedPaper, ReleaseToken
from backend.schemas.token_codec import to_base64
from backend.security.package import package_sha256
from backend.security.secure_files import write_secret
from backend.schemas.canonical import canonical_json, sha256_hex
from backend.core.sqlite_locked import locked
from backend.security.primitives import (CryptoError, b64d, b64e, ed25519_public_from_private, ed25519_sign,
                                        ed25519_verify, key_id)

from .edge import CentreCredential, EdgeError, VerifiedBundle, release_locally, token_fingerprint, verify_bundle
from .local_auth import CAND_COOKIE, OP_COOKIE, AuthFailure, LocalAuth, LocalClock, iso, new_candidate_secret, parse, sha

MANIFEST_LABEL = "ghost-paper/v1/response-manifest"
MANIFEST_SCHEMA = "ghostscore-manifest/v1"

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
    seq: int | None = Field(default=None, ge=1, le=2**53)  # client update counter; stale replays rejected


class OperatorLoginIn(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ConnectivityIn(BaseModel):
    online: bool


class SelectionChoiceIn(BaseModel):
    label: str = Field(pattern=r"^[ABC]$")


class RosterIn(BaseModel):
    model_config = {"extra": "forbid"}
    candidate_id: str = Field(min_length=4, max_length=41, pattern=r"^[A-Z0-9-]+$")
    hall_id: str | None = Field(default=None, max_length=32)
    terminal_id: str | None = Field(default=None, max_length=32)


class BundleImportIn(BaseModel):
    bundle: dict


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def signed_centre_headers(cred: CentreCredential, action: str, exam_id: str) -> dict:
    nonce = secrets.token_hex(12)
    issued = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sig = ed25519_sign(cred.ed25519_private, CENTRE_REQUEST_LABEL,
                       centre_request_message(action, exam_id, cred.centre_id, nonce, issued))
    return {"X-Centre-Id": cred.centre_id, "X-Centre-Nonce": nonce, "X-Centre-Issued-At": issued,
            "X-Centre-Signature": b64e(sig)}


def create_local_app(bundle_path: Path | None, credential_path: Path, data_dir: Path, *,
                     central_url: str | None = None, central_client: httpx.Client | None = None,
                     sync_interval_s: float = 600.0, exam_id: str | None = None,
                     authority_public_b64: str | None = None, ca_file: str | None = None,
                     cors_origins: list[str] | None = None, static_dir: Path | None = None,
                     duration_minutes: int = 180) -> FastAPI:
    cred = CentreCredential.load(credential_path)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    http = central_client or (httpx.Client(base_url=central_url, timeout=10.0, verify=ca_file or True)
                              if central_url else None)
    # Authority key pinned independently of any bundle: CLI argument, earlier pin, or first contact with central.
    pin_path = data_dir / "authority_pin.json"
    if authority_public_b64 is None and pin_path.exists():
        authority_public_b64 = json.loads(pin_path.read_text())["authority_public_b64"]
    if authority_public_b64 is None and http is not None and bundle_path is None:
        try:
            authority_public_b64 = http.get("/api/v1/trust-anchors").json()["authority_public_b64"]
        except (httpx.HTTPError, KeyError, ValueError):
            authority_public_b64 = None
    if authority_public_b64 is not None and not pin_path.exists():
        pin_path.write_text(json.dumps({"authority_public_b64": authority_public_b64,
                                        "pinned_at": _now(), "source": "provisioning"}))
    pinned = base64.b64decode(authority_public_b64) if authority_public_b64 else None
    stored_bundle = data_dir / "bundle.json"
    ctx: dict = {"vb": None, "roster": {}}

    def activate(bundle: dict) -> "VerifiedBundle":
        vb_ = verify_bundle(bundle, pinned_authority_public=pinned)
        if vb_.centre_id != cred.centre_id:
            raise EdgeError("bundle is for another centre")
        if exam_id and vb_.exam_id != exam_id:
            raise EdgeError("bundle is for another examination")
        if ctx["vb"] is not None and package_sha256(ctx["vb"].package) != package_sha256(vb_.package):
            raise EdgeError("a different bundle is already staged; refusing to replace it")
        if not stored_bundle.exists():
            stored_bundle.write_text(json.dumps(bundle))
        ctx["vb"], ctx["roster"] = vb_, {r["candidate_id"]: r for r in vb_.roster}
        return vb_

    if bundle_path is not None:
        activate(json.loads(Path(bundle_path).read_text()))  # fail fast if staging is invalid
    elif stored_bundle.exists():
        activate(json.loads(stored_bundle.read_text()))
    elif not exam_id:
        raise EdgeError("without a bundle, --exam is required")

    def exam() -> str:
        return ctx["vb"].exam_id if ctx["vb"] is not None else exam_id

    def need_bundle():
        if ctx["vb"] is None:
            raise HTTPException(409, "centre bundle not staged yet (fetch or import it after distribution)")
        return ctx["vb"]
    db = locked(sqlite3.connect(str(data_dir / "local.sqlite3"), check_same_thread=False))  # D056
    # Operator credential for centre-staff functions (release, export, connectivity, audit, sync).
    # Generated once, 0600, never logged; candidates authenticate with their own PIN/session.
    op_path = data_dir / "operator_token"
    if not op_path.exists():
        write_secret(op_path, secrets.token_urlsafe(32), exclusive=True)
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
    lock = threading.RLock()  # serialises every DB transaction (one shared connection, threadpool handlers)
    for col, decl in (("secret_sha", "TEXT"), ("last_seq", "INTEGER NOT NULL DEFAULT 0"), ("finalized_reason", "TEXT")):
        if col not in {r[1] for r in db.execute("PRAGMA table_info(sessions)")}:
            db.execute(f"ALTER TABLE sessions ADD COLUMN {col} {decl}")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS exam_window (id INTEGER PRIMARY KEY CHECK (id = 1), start_at TEXT NOT NULL,
            duration_min INTEGER NOT NULL, end_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS manifests (submission_id TEXT PRIMARY KEY, session_id TEXT UNIQUE NOT NULL,
            candidate_id TEXT UNIQUE NOT NULL, manifest_json TEXT NOT NULL, manifest_sha256 TEXT NOT NULL,
            signature_b64 TEXT NOT NULL, created_at TEXT NOT NULL, sync_status TEXT NOT NULL DEFAULT 'pending',
            sync_detail TEXT);
    """)
    db.commit()
    clock = LocalClock(db, lock)
    auth = LocalAuth(db, lock, clock)
    token_path = data_dir / "release_token.json"  # post-T release material, 0600: restart recovery (D051)
    ed_pub = ed25519_public_from_private(cred.ed25519_private)

    def persist(ev: AuditEvent) -> None:
        db.execute("INSERT INTO audit_local VALUES (?,?,?,0)", (ev.sequence, ev.event_sha256, ev.model_dump_json()))
        db.commit()

    head = db.execute("SELECT sequence, event_sha256 FROM audit_local ORDER BY sequence DESC LIMIT 1").fetchone()
    log = ChainWriter("centre", cred.centre_id, cred.ed25519_private, ed_pub, (head[0], head[1]) if head else None,
                      persist)
    state = {"paper": None, "online": http is not None}

    def audit(action, **details):
        return log.append(exam(), action, centre_id=cred.centre_id, details=details)

    def do_sync() -> dict:
        if http is None or not state["online"]:
            return {"synced": 0, "status": "offline"}
        rows = db.execute("SELECT sequence, body_json FROM audit_local WHERE synced=0 ORDER BY sequence").fetchall()
        if not rows:
            return {"synced": 0, "status": "up_to_date"}
        # send from the first unsynced event; central ingest is idempotent for already-known events
        events = [json.loads(r[1]) for r in rows]
        try:
            r = http.post(f"/api/v1/exams/{exam()}/audit/sync", json={"events": events},
                          headers=signed_centre_headers(cred, "audit_sync", exam()))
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
        audit(AuditAction.PACKAGE_DISTRIBUTED, stage="local_server_started", bundle_verified=ctx["vb"] is not None)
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

    app = FastAPI(title=f"Ghost Paper local exam server {cred.centre_id}", lifespan=lifespan)
    if cors_origins:
        from fastapi.middleware.cors import CORSMiddleware
        app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_methods=["GET", "POST", "PUT"],
                           allow_headers=["Content-Type", "X-Operator-Token", "X-GP-Request"],
                           allow_credentials=True)
    app.state.operator_token_path = op_path

    def operator(request: Request, x_operator_token: str | None = Header(default=None),
                 x_gp_request: str | None = Header(default=None)) -> str:
        if x_operator_token and hmac.compare_digest(x_operator_token, operator_token):
            return "operator-token"
        user = auth.operator_resolve(request.cookies.get(OP_COOKIE))
        if user is not None:
            # cookie sessions: unsafe methods need a custom header (blocks cross-site form/CSRF requests)
            if request.method not in ("GET", "HEAD") and x_gp_request != "1":
                raise HTTPException(403, "missing X-GP-Request header")
            return user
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

    def _window() -> dict | None:
        r = db.execute("SELECT start_at, duration_min, end_at FROM exam_window WHERE id=1").fetchone()
        return {"start_at": r[0], "duration_min": r[1], "end_at": r[2]} if r else None

    def _accept(paper: DistributedPaper, channel: str, fp: str, token_text: str, *, restored: bool = False) -> dict:
        raw_sha = hashlib.sha256(base64.b64decode(token_text.strip(), validate=True)).hexdigest()
        with lock:
            prev = db.execute("SELECT paper_id FROM release_state WHERE id=1").fetchone()
            if prev and prev[0] != paper.paper_id:
                raise HTTPException(409, "a different paper was already released at this centre")
            state["paper"] = paper
            now = clock.now()
            # FIRST release fixes the examination window; re-release or restart never moves it (D051).
            db.execute("INSERT OR IGNORE INTO release_state VALUES (1,?,?,?,?)", (iso(now), channel, fp, paper.paper_id))
            db.execute("INSERT OR IGNORE INTO exam_window VALUES (1,?,?,?)",
                       (iso(now), duration_minutes, iso(now + timedelta(minutes=duration_minutes))))
            db.commit()
            if not token_path.exists():
                write_secret(token_path, {"token_b64": token_text.strip(), "channel": channel}, exclusive=True)
        if restored:
            audit(AuditAction.PACKAGE_DECRYPTED, evidence_schema="decrypt-evidence/v1", channel=channel,
                  paper_id=paper.paper_id, restored_after_restart=True, token_raw_sha256=raw_sha)
            return {"released": True, "paper_id": paper.paper_id, "restored": True}
        # Non-secret correlation fields (decrypt-evidence/v1, D031). token_raw_sha256 is a hash of a
        # >=640-bit-entropy token; it lets central match the issued token without ever seeing it here.
        vb = need_bundle()
        pctx = vb.package.context
        audit(AuditAction.PACKAGE_DECRYPTED, evidence_schema="decrypt-evidence/v1", channel=channel,
              paper_id=paper.paper_id, questions=len(paper.questions), package_id=pctx.package_id,
              package_sha256=package_sha256(vb.package), merkle_root=vb.commitment.merkle_root_sha256,
              release_at=pctx.release_at, token_raw_sha256=raw_sha)
        return {"released": True, "paper_id": paper.paper_id, "questions": len(paper.questions), "channel": channel}

    # restart recovery: the paper was released before this process started -> decrypt it again locally
    if ctx["vb"] is not None and token_path.exists():
        try:
            saved = json.loads(token_path.read_text())
            _accept(release_locally(ctx["vb"], cred, saved["token_b64"],
                                    channel="online" if saved["channel"] == "online" else "offline"),
                    saved["channel"], token_fingerprint(saved["token_b64"]), saved["token_b64"], restored=True)
        except (EdgeError, KeyError, ValueError, HTTPException) as exc:
            audit(AuditAction.INTEGRITY_FAILURE, stage="restart_restore", reason=str(exc)[:80])

    @app.get("/local/v1/status")
    def status() -> dict:
        vb = ctx["vb"]
        rs = db.execute("SELECT released_at, channel, paper_id FROM release_state WHERE id=1").fetchone()
        unsynced = db.execute("SELECT COUNT(*) FROM audit_local WHERE synced=0").fetchone()[0]
        stage = "awaiting_bundle" if vb is None else ("released" if state["paper"] is not None else "staged")
        return {"exam_id": exam(), "centre_id": cred.centre_id, "stage": stage, "bundle_verified": vb is not None,
                "authority_key_pinned": pinned is not None,
                "release_at": vb.package.context.release_at if vb else None,
                "paper_in_memory": state["paper"] is not None,
                "previously_released": {"at": rs[0], "channel": rs[1], "paper_id": rs[2]} if rs else None,
                "connectivity": "online" if state["online"] else "offline",
                "central_configured": http is not None, "unsynced_audit_events": unsynced,
                "merkle_root": vb.commitment.merkle_root_sha256 if vb else None,
                "candidates_registered": len(ctx["roster"]), "operators_configured": auth.operator_count(),
                "exam_window": _window(),
                "sessions": db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
                "submitted": db.execute("SELECT COUNT(*) FROM sessions WHERE submitted_at IS NOT NULL").fetchone()[0]}

    def central(method: str, path: str, action: str, **kw):
        if http is None:
            raise HTTPException(503, "no central URL configured on this centre server")
        if not state["online"]:
            raise HTTPException(503, "centre is in offline mode")
        try:
            return http.request(method, path, headers=signed_centre_headers(cred, action, exam()), **kw)
        except httpx.HTTPError as exc:
            state["online"] = False
            audit(AuditAction.CONNECTIVITY_CHANGED, online=False, reason=type(exc).__name__)
            raise HTTPException(503, "central authority unreachable")

    def _passthrough(r: httpx.Response):
        try:
            body = r.json()
        except ValueError:
            body = {"detail": r.text[:300]}
        return JSONResponse(status_code=r.status_code, content=body)

    @app.get("/local/v1/selection", dependencies=[Depends(operator)])
    def selection_view():
        """Blind A/B/C options for this centre (labels only; paper ids never leave central)."""
        r = central("GET", f"/api/v1/exams/{exam()}/selection/{cred.centre_id}", "selection_view")
        return _passthrough(r)

    @app.post("/local/v1/selection", dependencies=[Depends(operator)])
    def selection_choose(body: SelectionChoiceIn):
        """Sign the superintendent's choice with the centre key HELD ON THIS SERVER, then submit it."""
        from backend.integrity import selection as sel
        v = central("GET", f"/api/v1/exams/{exam()}/selection/{cred.centre_id}", "selection_view")
        if v.status_code != 200:
            return _passthrough(v)
        sig = ed25519_sign(cred.ed25519_private, sel.SELECTION_LABEL,
                           sel.selection_message(exam(), cred.centre_id, body.label, v.json()["label_commitment"]))
        r = central("POST", f"/api/v1/exams/{exam()}/selection/{cred.centre_id}", "selection_submit",
                    json={"label": body.label, "signature_b64": b64e(sig)})
        if r.status_code == 200:
            audit(AuditAction.SELECTION_CONFIRMED, label=body.label, signed_locally=True)
        return _passthrough(r)

    def _staged(vb) -> dict:
        audit(AuditAction.PACKAGE_DISTRIBUTED, stage="bundle_staged", package_id=vb.package.context.package_id,
              merkle_root=vb.commitment.merkle_root_sha256, candidates=len(vb.roster))
        return {"staged": True, "exam_id": vb.exam_id, "centre_id": vb.centre_id,
                "package_id": vb.package.context.package_id, "release_at": vb.package.context.release_at,
                "merkle_root": vb.commitment.merkle_root_sha256, "candidates": len(vb.roster),
                "checks": ["package signature", "signed assignment root", "Merkle inclusion proof",
                           "leaf binds this package", "roster signature",
                           "authority key matches provisioning pin" if pinned else "authority key NOT pinned"]}

    @app.post("/local/v1/bundle:fetch", dependencies=[Depends(operator)])
    def bundle_fetch():
        r = central("GET", f"/api/v1/exams/{exam()}/packages/{cred.centre_id}", "package")
        if r.status_code != 200:
            return _passthrough(r)
        try:
            return _staged(activate(r.json()))
        except (EdgeError, KeyError, ValueError) as exc:
            audit(AuditAction.INTEGRITY_FAILURE, stage="bundle_fetch", reason=str(exc)[:80])
            return JSONResponse(status_code=422, content={"detail": str(exc), "code": "bundle_rejected"})

    @app.post("/local/v1/bundle:import", dependencies=[Depends(operator)])
    def bundle_import(body: BundleImportIn):
        try:
            return _staged(activate(body.bundle))
        except (EdgeError, KeyError, ValueError) as exc:
            audit(AuditAction.INTEGRITY_FAILURE, stage="bundle_import", reason=str(exc)[:80])
            return JSONResponse(status_code=422, content={"detail": str(exc), "code": "bundle_rejected"})

    @app.post("/local/v1/release", dependencies=[Depends(operator)])
    def release_offline(body: TokenIn):
        vb = need_bundle()
        fp = token_fingerprint(body.token_b64)
        try:
            paper = release_locally(vb, cred, body.token_b64)
        except EdgeError as exc:
            audit(AuditAction.INVALID_TOKEN, channel=body.channel, token_fingerprint=fp, reason=str(exc)[:80])
            return JSONResponse(status_code=403, content={"detail": str(exc), "code": "token_rejected"})
        return _accept(paper, body.channel, fp, body.token_b64)

    @app.post("/local/v1/release/online", dependencies=[Depends(operator)])
    def release_online():
        vb = need_bundle()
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

    def _cookie(resp: Response, request: Request, name: str, value: str, max_age: int, path: str = "/local/") -> None:
        resp.set_cookie(name, value, max_age=max_age, path=path, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")

    # ---------------------------------------------------------------- superintendent (centre-local) session
    @app.post("/local/v1/operator/login")
    def operator_login(body: OperatorLoginIn, request: Request, response: Response):
        try:
            tok, exp = auth.operator_login(body.username, body.password)
        except AuthFailure as exc:
            audit(AuditAction.AUTH_REJECTED, stage="operator_login", code=exc.code)
            return JSONResponse(status_code=exc.status, content={"detail": exc.detail, "code": exc.code})
        _cookie(response, request, OP_COOKIE, tok, 8 * 3600)
        audit(AuditAction.CENTRE_AUTHENTICATED, event="operator_login", operator=body.username)
        return {"username": body.username, "centre_id": cred.centre_id, "exam_id": exam(), "expires_at": exp}

    @app.get("/local/v1/operator/session")
    def operator_session(who: str = Depends(operator)):
        return {"username": who, "centre_id": cred.centre_id, "exam_id": exam()}

    @app.post("/local/v1/operator/logout")
    def operator_logout(request: Request, response: Response):
        auth.operator_logout(request.cookies.get(OP_COOKIE))
        response.delete_cookie(OP_COOKIE, path="/local/")
        return {"logged_out": True}

    # ---------------------------------------------------------------- roster via central (D055: one sign-in)
    def _roster_call(method: str, who: str, body: dict | None = None):
        from backend.core.system import roster_action
        if who == "operator-token":
            raise HTTPException(403, "sign in as a named superintendent to manage the roster")
        path = f"/api/v1/exams/{exam()}/centres/{cred.centre_id}/roster:centre"
        action = roster_action("list" if method == "GET" else "register", who, body)
        if http is None:
            raise HTTPException(503, "no central URL configured on this centre server")
        if not state["online"]:
            raise HTTPException(503, "centre is in offline mode; the roster is managed at central before distribution")
        headers = {**signed_centre_headers(cred, action, exam()), "X-Centre-Operator": who}
        try:
            return http.request(method, path, headers=headers, **({"json": body} if body is not None else {}))
        except httpx.HTTPError as exc:
            state["online"] = False
            audit(AuditAction.CONNECTIVITY_CHANGED, online=False, reason=type(exc).__name__)
            raise HTTPException(503, "central authority unreachable")

    @app.get("/local/v1/roster")
    def roster_list(who: str = Depends(operator)):
        return _passthrough(_roster_call("GET", who))

    @app.post("/local/v1/roster")
    def roster_register(body: RosterIn, who: str = Depends(operator)):
        r = _roster_call("POST", who, body.model_dump())
        if r.status_code == 201:
            audit(AuditAction.CANDIDATE_SESSION, event="roster_registered_via_central", candidate_id=body.candidate_id,
                  operator=who)
            return JSONResponse(status_code=201, content=r.json(), headers={"Cache-Control": "no-store"})
        return _passthrough(r)

    @app.post("/local/v1/candidates/{candidate_id}/unlock", dependencies=[Depends(operator)])
    def candidate_unlock(candidate_id: str):
        auth.unlock_candidate(candidate_id)
        audit(AuditAction.CANDIDATE_SESSION, event="pin_lock_cleared", candidate_id=candidate_id)
        return {"unlocked": candidate_id}

    # ---------------------------------------------------------------- candidates
    @app.post("/local/v1/sessions")
    def login(body: LoginIn, request: Request, response: Response):
        need_bundle()
        try:
            auth.candidate_check_lock(body.candidate_id)
        except AuthFailure as exc:
            audit(AuditAction.AUTH_REJECTED, stage="candidate_login", code=exc.code)
            return JSONResponse(status_code=exc.status, content={"detail": exc.detail, "code": exc.code})
        entry = ctx["roster"].get(body.candidate_id)
        ok = False
        if entry is not None:
            digest = hashlib.scrypt(body.pin.encode(), salt=bytes.fromhex(entry["salt_hex"]), n=2**12, r=8, p=1).hex()
            ok = hmac.compare_digest(digest, entry["pin_scrypt_hex"])
        if not ok:
            if entry is not None:
                auth.candidate_failure(body.candidate_id)
            audit(AuditAction.AUTH_REJECTED, stage="candidate_login")
            raise HTTPException(403, "invalid admit card credentials")
        auth.candidate_success(body.candidate_id)
        secret = new_candidate_secret()  # fresh on every login: any older browser/terminal loses access
        with lock:
            row = db.execute("SELECT session_id FROM sessions WHERE candidate_id=?", (body.candidate_id,)).fetchone()
            if row:
                db.execute("UPDATE sessions SET secret_sha=? WHERE session_id=?", (sha(secret), row[0]))
                sid, resumed = row[0], True
            else:
                sid, resumed = secrets.token_urlsafe(16), False
                db.execute("INSERT INTO sessions (session_id, candidate_id, seed_hex, created_at, secret_sha) "
                           "VALUES (?,?,?,?,?)", (sid, body.candidate_id, secrets.token_hex(16), iso(clock.now()),
                                                  sha(secret)))
            db.commit()
        _cookie(response, request, CAND_COOKIE, secret, 12 * 3600)
        audit(AuditAction.CANDIDATE_SESSION, event="resumed" if resumed else "started", candidate_id=body.candidate_id)
        return {"session_id": sid, "resumed": resumed}

    def _deadline(sid: str) -> str | None:
        """Common, immutable window fixed at the FIRST release on this server (D051); never per-login."""
        w = _window()
        return w["end_at"] if w else None

    def _session(sid: str, request: Request, x_candidate_secret: str | None):
        row = db.execute("SELECT candidate_id, seed_hex, submitted_at, secret_sha, last_seq FROM sessions "
                         "WHERE session_id=?", (sid,)).fetchone()
        presented = x_candidate_secret or request.cookies.get(CAND_COOKIE) or ""
        if row is None or not row[3] or not hmac.compare_digest(sha(presented), row[3]):
            audit(AuditAction.AUTH_REJECTED, stage="candidate_session")
            raise HTTPException(401, "candidate session not authenticated on this terminal")
        if request.method not in ("GET", "HEAD") and not x_candidate_secret and \
                request.headers.get("x-gp-request") != "1":
            raise HTTPException(403, "missing X-GP-Request header")
        return row

    def _finalize(sid: str, cand: str, reason: str) -> dict:
        """Atomically close the session and write ONE centre-signed response manifest (no answer key)."""
        with lock:
            m = db.execute("SELECT manifest_json, manifest_sha256, signature_b64, submission_id FROM manifests "
                           "WHERE session_id=?", (sid,)).fetchone()
            if m is None:
                now = clock.now()
                w = _window()
                submitted_at = iso(now) if reason == "candidate" or w is None else w["end_at"]
                rows = db.execute("SELECT question_id, original_label, saved_at FROM responses WHERE session_id=? "
                                  "ORDER BY question_id", (sid,)).fetchall()
                paper_id = db.execute("SELECT paper_id FROM release_state WHERE id=1").fetchone()
                body = {"schema": MANIFEST_SCHEMA, "exam_id": exam(), "centre_id": cred.centre_id,
                        "candidate_id": cand, "session_id": sid, "paper_id": paper_id[0] if paper_id else None,
                        "submission_id": "SUB-" + secrets.token_hex(8), "finalized_reason": reason,
                        "submitted_at": submitted_at, "window_end_at": w["end_at"] if w else None,
                        "responses": [{"question_id": q, "original_label": lab} for q, lab, _ in rows],
                        "answered": sum(1 for _, lab, _ in rows if lab is not None),
                        "centre_key_id": key_id(ed_pub)}
                raw = canonical_json(body)
                sig = b64e(ed25519_sign(cred.ed25519_private, MANIFEST_LABEL, raw))
                db.execute("UPDATE sessions SET submitted_at=?, finalized_reason=? WHERE session_id=? "
                           "AND submitted_at IS NULL", (submitted_at, reason, sid))
                db.execute("INSERT INTO manifests (submission_id, session_id, candidate_id, manifest_json, "
                           "manifest_sha256, signature_b64, created_at) VALUES (?,?,?,?,?,?,?)",
                           (body["submission_id"], sid, cand, raw.decode(), sha256_hex(raw), sig, iso(now)))
                db.commit()
                audit(AuditAction.CANDIDATE_SESSION, event="submitted", candidate_id=cand, answered=body["answered"],
                      reason=reason, manifest_sha256=sha256_hex(raw))
                m = (raw.decode(), sha256_hex(raw), sig, body["submission_id"])
        man = json.loads(m[0])
        return {"submitted": True, "receipt": {"submission_id": m[3], "manifest_sha256": m[1], "signature_b64": m[2],
                                               "centre_id": cred.centre_id, "centre_key_id": man["centre_key_id"],
                                               "submitted_at": man["submitted_at"], "answered": man["answered"],
                                               "finalized_reason": man["finalized_reason"]}}

    def _expired() -> bool:
        w = _window()
        return w is not None and clock.now() > parse(w["end_at"])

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
    def paper_view(sid: str, request: Request, x_candidate_secret: str | None = Header(default=None)):
        cand, seed, submitted, _, _ = _session(sid, request, x_candidate_secret)
        view = _view(seed, _paper())
        if not submitted and _expired():
            _finalize(sid, cand, "deadline")
        saved = {r[0]: r[1] for r in db.execute("SELECT question_id, original_label FROM responses WHERE session_id=?",
                                                (sid,))}
        for q in view:
            orig = saved.get(q["question_id"])
            q["answered"] = orig is not None
            q["selected_display_label"] = next((o["display_label"] for o in q["options"] if o["_orig"] == orig), None)
            for o in q["options"]:
                o.pop("_orig")
        submitted = db.execute("SELECT submitted_at FROM sessions WHERE session_id=?", (sid,)).fetchone()[0]
        w = _window()
        return {"candidate_id": cand, "questions": view, "marks_per_question": 1,
                "duration_minutes": w["duration_min"] if w else duration_minutes, "deadline_at": _deadline(sid),
                "window_start_at": w["start_at"] if w else None, "server_time": iso(clock.now()),
                "submitted_at": submitted}

    @app.put("/local/v1/sessions/{sid}/responses")
    def save_answer(sid: str, body: AnswerIn, request: Request, x_candidate_secret: str | None = Header(default=None)):
        cand, seed, submitted, _, last_seq = _session(sid, request, x_candidate_secret)
        if submitted:
            raise HTTPException(409, "already submitted")
        if _expired():  # deadline is exact: the durable state at the deadline is final
            _finalize(sid, cand, "deadline")
            audit(AuditAction.AUTH_REJECTED, stage="response_after_deadline", candidate_id=cand)
            raise HTTPException(409, "examination time is over; responses are closed")
        view = {q["question_id"]: q for q in _view(seed, _paper())}
        q = view.get(body.question_id)
        if q is None:
            raise HTTPException(404, "question not in this paper")
        orig = None
        if body.display_label:
            orig = next(o["_orig"] for o in q["options"] if o["display_label"] == body.display_label)
        with lock:
            cur = db.execute("SELECT last_seq, submitted_at FROM sessions WHERE session_id=?", (sid,)).fetchone()
            if cur[1]:
                raise HTTPException(409, "already submitted")
            if body.seq is not None and body.seq <= cur[0]:
                return JSONResponse(status_code=409, content={"detail": "stale update (a newer one was saved)",
                                                              "code": "stale_update", "last_seq": cur[0]})
            now = iso(clock.now())
            db.execute("INSERT INTO responses VALUES (?,?,?,?) ON CONFLICT(session_id, question_id) DO UPDATE SET "
                       "original_label=excluded.original_label, saved_at=excluded.saved_at",
                       (sid, body.question_id, orig, now))
            if body.seq is not None:
                db.execute("UPDATE sessions SET last_seq=? WHERE session_id=?", (body.seq, sid))
            db.commit()
        audit(AuditAction.CANDIDATE_RESPONSE, candidate_id=cand, question_id=body.question_id,
              answered=orig is not None)
        return {"saved": True, "question_id": body.question_id, "saved_at": now, "seq": body.seq}

    @app.post("/local/v1/sessions/{sid}/submit")
    def submit(sid: str, request: Request, x_candidate_secret: str | None = Header(default=None)):
        cand, _, submitted, _, _ = _session(sid, request, x_candidate_secret)
        return _finalize(sid, cand, "deadline" if _expired() else "candidate")

    @app.get("/local/v1/sessions/{sid}/receipt")
    def receipt(sid: str, request: Request, x_candidate_secret: str | None = Header(default=None)):
        cand, _, submitted, _, _ = _session(sid, request, x_candidate_secret)
        if not submitted:
            if not _expired():
                raise HTTPException(409, "not submitted yet")
            return _finalize(sid, cand, "deadline")
        return _finalize(sid, cand, "candidate")  # returns the existing manifest; never re-signs

    @app.get("/local/v1/manifests", dependencies=[Depends(operator)])
    def manifests_export():
        """Centre-signed response manifests (no answer keys, no paper content) for central scoring. Each one is
        re-verified here: its SHA-256 and its Ed25519 signature under this centre's key (`signature_verified`)."""
        rows = db.execute("SELECT manifest_json, manifest_sha256, signature_b64, sync_status FROM manifests "
                          "ORDER BY candidate_id").fetchall()

        def ok(text: str, digest: str, sig: str) -> bool:
            raw = text.encode()
            try:
                ed25519_verify(ed_pub, MANIFEST_LABEL, raw, b64d(sig, what="signature"))
            except CryptoError:
                return False
            return sha256_hex(raw) == digest

        return {"exam_id": exam(), "centre_id": cred.centre_id, "centre_key_id": key_id(ed_pub),
                "label": MANIFEST_LABEL, "manifests": [{"manifest": json.loads(a), "manifest_sha256": b,
                                                        "signature_b64": c, "sync_status": d,
                                                        "signature_verified": ok(a, b, c)} for a, b, c, d in rows]}

    @app.get("/local/v1/delivery", dependencies=[Depends(operator)])
    def delivery_view():
        """Phase 2 item 1: how the ONE decrypted paper reaches each candidate. Question ids, their per-candidate
        order and each question's option permutation (original labels) only: never question or option text."""
        paper = _paper()
        ids = sorted(q.question_id for q in paper.questions)
        rows = db.execute("SELECT candidate_id, seed_hex FROM sessions ORDER BY candidate_id").fetchall()
        cands = []
        for cand, seed in rows:
            v = _view(seed, paper)
            order = [q["question_id"] for q in v]
            cands.append({"candidate_id": cand, "question_order": order,
                          "option_order": {q["question_id"]: "".join(o["_orig"] for o in q["options"]) for q in v},
                          "same_question_set": sorted(order) == ids})
        return {"exam_id": exam(), "centre_id": cred.centre_id, "paper_id": paper.paper_id,
                "questions": len(ids), "question_ids": ids, "candidates": cands,
                "all_same_question_set": all(c["same_question_set"] for c in cands),
                "note": "One paper per centre. Each candidate sees the same questions in a deterministic per-candidate "
                        "order, with options shuffled; the server maps every displayed label back to the original "
                        "option, so scoring uses original question and option ids."}

    @app.get("/local/v1/responses", dependencies=[Depends(operator)])
    def responses_export():
        """Candidate responses only (original labels) — no paper content."""
        rows = db.execute("SELECT s.candidate_id, r.question_id, r.original_label FROM responses r "
                          "JOIN sessions s USING(session_id) ORDER BY s.candidate_id, r.question_id").fetchall()
        return {"exam_id": exam(), "centre_id": cred.centre_id,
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
    app.state.clock = clock
    app.state.bundle = ctx["vb"]
    app.state.ctx = ctx
    if static_dir is not None:
        from backend.api.spa import mount_spa
        mount_spa(app, Path(static_dir), api_prefixes=("/local/",), runtime_config={
            "central_api_url": (central_url or "").rstrip("/"), "local_api_url": "", "host_role": "centre",
            "centre_id": cred.centre_id})
    return app
