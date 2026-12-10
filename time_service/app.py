"""Independent time-release service (separate process, separate storage).

    python -m time_service --port 8100 --data-dir data/time_service \
        --authority-public-b64 <central authority Ed25519 public key>

Per exam release context (exam_id, release_at) it generates one X25519 epoch
keypair. The public key and its commitment are published (signed) at once;
the private key — the 32-byte "time factor" — is revealed only when THIS
service's clock reaches release_at. Epoch records are immutable.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.schemas.canonical import canonical_json
from backend.security.keystore import load_or_create_signing
from backend.security.package import time_commitment
from backend.security.secure_files import restrict
from backend.core.sqlite_locked import locked
from backend.security.primitives import (CryptoError, b64d, b64e, ed25519_sign, ed25519_verify, key_id,
                                         x25519_clamp, x25519_generate)

from .clock import Clock, SystemClock, fmt_utc, parse_utc

EXAM_RE = re.compile(r"^EX-[A-Z0-9]{2,12}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
REGISTER_LABEL = "time-epoch-register"
EPOCH_LABEL = "time-epoch"
REVEAL_LABEL = "time-epoch-reveal"


def register_message(exam_id: str, release_at: str) -> bytes:
    return canonical_json({"exam_id": exam_id, "release_at": release_at})


def epoch_message(exam_id: str, release_at: str, public_b64: str, commitment: str) -> bytes:
    return canonical_json({"exam_id": exam_id, "release_at": release_at, "epoch_public_key_b64": public_b64,
                           "commitment": commitment})


def reveal_message(exam_id: str, release_at: str, private_b64: str) -> bytes:
    return canonical_json({"exam_id": exam_id, "release_at": release_at, "epoch_private_key_b64": private_b64})


class RegisterRequest(BaseModel):
    exam_id: str = Field(pattern=EXAM_RE.pattern)
    release_at: str = Field(pattern=TS_RE.pattern)
    authority_signature_b64: str


class _Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = locked(sqlite3.connect(str(path), check_same_thread=False))  # D056: thread-pool safe
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS epochs (
                exam_id TEXT PRIMARY KEY, release_at TEXT NOT NULL, public_b64 TEXT NOT NULL UNIQUE,
                private_b64 TEXT NOT NULL, commitment TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS epochs_no_update BEFORE UPDATE ON epochs
                BEGIN SELECT RAISE(ABORT, 'epoch records are immutable'); END;
            CREATE TRIGGER IF NOT EXISTS epochs_no_delete BEFORE DELETE ON epochs
                BEGIN SELECT RAISE(ABORT, 'epoch records are immutable'); END;
            """
        )
        self.db.commit()
        restrict(path)  # holds epoch private keys: owner-only on POSIX and Windows

    def get(self, exam_id: str):
        return self.db.execute("SELECT exam_id, release_at, public_b64, private_b64, commitment, created_at "
                               "FROM epochs WHERE exam_id=?", (exam_id,)).fetchone()


def create_app(data_dir: Path, authority_public: bytes, clock: Clock | None = None) -> FastAPI:
    clock = clock or SystemClock()
    data_dir = Path(data_dir)
    identity = load_or_create_signing(data_dir / "service_signing.json", "time-service")
    store = _Store(data_dir / "epochs.sqlite3")
    app = FastAPI(title="Ghost Paper Time-Release Service", version="1.0.0")

    def public_view(row) -> dict:
        exam_id, release_at, pub_b64, _priv, commitment, created_at = row
        sig = ed25519_sign(identity.private, EPOCH_LABEL, epoch_message(exam_id, release_at, pub_b64, commitment))
        return {"exam_id": exam_id, "release_at": release_at, "epoch_public_key_b64": pub_b64,
                "commitment": commitment, "created_at": created_at, "service_key_id": identity.key_id,
                "signature_b64": b64e(sig)}

    @app.get("/v1/health")
    def health() -> dict:
        return {"status": "ok", "service_time": fmt_utc(clock.now()), "service_key_id": identity.key_id}

    @app.get("/v1/identity")
    def ident() -> dict:
        return {"service_public_key_b64": b64e(identity.public), "service_key_id": identity.key_id}

    @app.post("/v1/epochs")
    def register(req: RegisterRequest) -> dict:
        try:
            ed25519_verify(authority_public, REGISTER_LABEL, register_message(req.exam_id, req.release_at),
                           b64d(req.authority_signature_b64, expected_len=64, what="signature"))
        except CryptoError:
            raise HTTPException(403, "registration not signed by the provisioning authority")
        try:
            t = parse_utc(req.release_at)
        except ValueError:
            raise HTTPException(422, "invalid release_at")
        row = store.get(req.exam_id)
        if row is not None:
            if row[1] != req.release_at:
                raise HTTPException(409, "release time for this exam is already committed and cannot change")
            return public_view(row)  # idempotent: same context returns the SAME key
        if t <= clock.now():
            raise HTTPException(422, "release_at must be in the future")
        priv, pub = x25519_generate()
        priv = x25519_clamp(priv)  # canonical encoding of the 32-byte time factor
        pub_b64 = b64e(pub)
        commitment = time_commitment(req.exam_id, req.release_at, pub)
        try:
            store.db.execute("INSERT INTO epochs VALUES (?,?,?,?,?,?)",
                             (req.exam_id, req.release_at, pub_b64, b64e(priv), commitment, fmt_utc(clock.now())))
            store.db.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "epoch already exists")
        del priv
        return public_view(store.get(req.exam_id))

    @app.get("/v1/epochs/{exam_id}")
    def get_epoch(exam_id: str) -> dict:
        row = store.get(exam_id)
        if row is None:
            raise HTTPException(404, "unknown exam")
        return public_view(row)

    @app.get("/v1/epochs/{exam_id}/reveal")
    def reveal(exam_id: str):
        row = store.get(exam_id)
        if row is None:
            raise HTTPException(404, "unknown exam")
        now = clock.now()
        t = parse_utc(row[1])
        if now < t:
            return JSONResponse(status_code=403, content={
                "detail": "release time not reached (time service clock)",
                "release_at": row[1], "service_time": fmt_utc(now), "seconds_remaining": round(t - now, 3)})
        sig = ed25519_sign(identity.private, REVEAL_LABEL, reveal_message(row[0], row[1], row[3]))
        return {"exam_id": row[0], "release_at": row[1], "epoch_private_key_b64": row[3],
                "service_time": fmt_utc(now), "service_key_id": identity.key_id, "signature_b64": b64e(sig)}

    app.state.identity_public = identity.public
    return app
