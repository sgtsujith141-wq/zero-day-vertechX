"""Shared helpers for M1 forensic tests (synthetic data only)."""

import base64
import hashlib

from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings
from backend.forensics.reader import ForensicReader
from backend.integrity.audit import ChainWriter
from backend.schemas.models import AuditAction
from backend.security.package import package_sha256
from backend.security.primitives import ed25519_public_from_private
from offline_client.server import create_local_app
from tests.harness import EXAM
from time_service.client import TimeServiceClient


def reader(env) -> ForensicReader:
    return ForensicReader.from_system(env.system)


def record(env, cid):
    return next(r for r in reader(env).release_evidence(EXAM).records if r.centre_id == cid)


def central_api(env):
    return create_app(time_client=TimeServiceClient(env.ts_app.state.identity_public, client=TestClient(env.ts_app)),
                      settings=Settings(data_dir=env.tmp / "data", database_path=env.tmp / "data" / "central.sqlite3"))


def local_app(env, cid, **kw):
    app = create_local_app(env.bundle_path(cid), env.creds[cid], env.tmp / "local" / cid, **kw)
    return TestClient(app, headers={"X-Operator-Token": app.state.operator_token_path.read_text().strip()})


def centre_writer(env, cid, events: list, *, key=None, head=None):
    """A centre's own chain writer (what a — possibly compromised — local server could sign)."""
    priv = key or env.cred(cid).ed25519_private
    if head is None:
        h = env.system.audit.head(cid)
        head = h
    return ChainWriter("centre", cid, priv, ed25519_public_from_private(priv), head, events.append)


def decrypt_details(env, cid, *, token_b64=None, channel="manual", **override):
    s = env.system
    pkg = s.package(EXAM, cid)
    d = {"evidence_schema": "decrypt-evidence/v1", "channel": channel, "paper_id": pkg.context.paper_id,
         "questions": 90, "package_id": pkg.context.package_id, "package_sha256": package_sha256(pkg),
         "merkle_root": s.assignment_commitment(EXAM).merkle_root_sha256, "release_at": pkg.context.release_at,
         "token_raw_sha256": hashlib.sha256(base64.b64decode(token_b64)).hexdigest() if token_b64 else "0" * 64}
    d.update(override)
    return d


def emit_decrypt(env, cid, details, *, key=None):
    events = []
    w = centre_writer(env, cid, events, key=key)
    w.append(EXAM, AuditAction.PACKAGE_DECRYPTED, centre_id=cid, details=details)
    return events
