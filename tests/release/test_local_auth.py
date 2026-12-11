"""D051 centre-local security: superintendent sessions, candidate session binding, immutable exam window,
clock rollback, stale-update replay, deadline finalisation and centre-signed response manifests."""

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend.schemas.canonical import canonical_json
from backend.security.primitives import b64d, ed25519_public_from_private, ed25519_verify
from offline_client.edge import CentreCredential
from offline_client.local_auth import LocalAuth, LocalClock
from offline_client.server import MANIFEST_LABEL, create_local_app
from tests.harness import EXAM, build, to_state

PW = "correct horse battery"


@pytest.fixture
def released(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    return env


def _cards(env, cid):
    return json.loads((env.tmp / "data" / "distribution" / EXAM / f"{cid}.admit_cards.SYNTHETIC.json").read_text())


def _app(env, cid, **kw):
    return create_local_app(env.bundle_path(cid), env.creds[cid], env.tmp / "local" / cid, **kw)


def _add_operator(env, cid, user="supt.c001"):
    d = env.tmp / "local" / cid
    db = sqlite3.connect(str(d / "local.sqlite3"))
    lock = threading.RLock()
    LocalAuth(db, lock, LocalClock(db, lock)).add_operator(user, PW)
    db.close()


def test_superintendent_local_session_replaces_pasted_token(released):
    cid = "C001"
    app = _app(released, cid)
    _add_operator(released, cid)
    with TestClient(app) as c:
        assert c.get("/local/v1/operator/session").status_code == 401
        assert c.post("/local/v1/operator/login", json={"username": "supt.c001", "password": "wrong"}).status_code == 401
        r = c.post("/local/v1/operator/login", json={"username": "supt.c001", "password": PW})
        assert r.status_code == 200 and "gpo_" not in r.text  # secret only in the HttpOnly cookie
        assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
        assert c.get("/local/v1/operator/session").json()["username"] == "supt.c001"
        # unsafe cookie-authenticated requests need the custom header (CSRF guard)
        assert c.post("/local/v1/connectivity", json={"online": False}).status_code == 403
        assert c.post("/local/v1/connectivity", json={"online": False}, headers={"X-GP-Request": "1"}).status_code == 200
        c.post("/local/v1/operator/logout")
        assert c.get("/local/v1/audit").status_code == 401


def test_operator_lockout(released):
    cid = "C002"
    app = _app(released, cid)
    _add_operator(released, cid)
    with TestClient(app) as c:
        for _ in range(5):
            c.post("/local/v1/operator/login", json={"username": "supt.c001", "password": "nope"})
        r = c.post("/local/v1/operator/login", json={"username": "supt.c001", "password": PW})
        assert r.status_code == 423 and r.json()["code"] == "account_locked"


def test_candidate_session_id_alone_is_not_authorisation(released):
    cid = "C003"  # an ONLINE centre: the emergency offline path needs a recorded reason
    tok = released.system.issue_offline_token(EXAM, cid, emergency_reason="test: central link failed before T")["token_b64"]
    app = _app(released, cid)
    op = {"X-Operator-Token": app.state.operator_token_path.read_text().strip()}
    a, b = _cards(released, cid)[:2]
    with TestClient(app) as c, TestClient(app) as other:
        c.post("/local/v1/release", json={"token_b64": tok}, headers=op)
        r = c.post("/local/v1/sessions", json={"candidate_id": a["candidate_id"], "pin": a["pin"]})
        sid = r.json()["session_id"]
        secret_a = r.cookies["gp_cand"]
        assert c.get(f"/local/v1/sessions/{sid}/paper").status_code == 200
        # another terminal that knows only the session id gets nothing
        assert other.get(f"/local/v1/sessions/{sid}/paper").status_code == 401
        # candidate B's secret cannot read candidate A's session (cross-session access)
        rb = other.post("/local/v1/sessions", json={"candidate_id": b["candidate_id"], "pin": b["pin"]})
        assert other.get(f"/local/v1/sessions/{sid}/paper").status_code == 401
        assert other.get(f"/local/v1/sessions/{rb.json()['session_id']}/paper").status_code == 200
        # resuming elsewhere invalidates the old terminal's secret
        other.post("/local/v1/sessions", json={"candidate_id": a["candidate_id"], "pin": a["pin"]})
        assert c.get(f"/local/v1/sessions/{sid}/paper", headers={"X-Candidate-Secret": secret_a}).status_code == 401


def test_candidate_pin_lockout_and_superintendent_unlock(released):
    cid = "C004"
    app = _app(released, cid)
    op = {"X-Operator-Token": app.state.operator_token_path.read_text().strip()}
    card = _cards(released, cid)[0]
    wrong = "000001" if card["pin"] != "000001" else "000002"
    with TestClient(app) as c:
        for _ in range(5):
            assert c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": wrong}).status_code == 403
        r = c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]})
        assert r.status_code == 423
        c.post(f"/local/v1/candidates/{card['candidate_id']}/unlock", headers=op)
        assert c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]}).status_code == 200


def test_window_immutable_stale_replay_deadline_and_signed_manifest(released):
    cid = "C005"
    tok = released.system.issue_offline_token(EXAM, cid)["token_b64"]
    app = _app(released, cid, duration_minutes=1)
    op = {"X-Operator-Token": app.state.operator_token_path.read_text().strip()}
    card = _cards(released, cid)[0]
    h = {"X-GP-Request": "1"}
    with TestClient(app) as c:
        c.post("/local/v1/release", json={"token_b64": tok}, headers=op)
        w1 = c.get("/local/v1/status").json()["exam_window"]
        assert c.post("/local/v1/release", json={"token_b64": tok}, headers=op).status_code == 200
        assert c.get("/local/v1/status").json()["exam_window"] == w1  # repeated release cannot extend
        sid = c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]}).json()["session_id"]
        qs = c.get(f"/local/v1/sessions/{sid}/paper").json()["questions"]
        q = qs[0]["question_id"]
        assert c.put(f"/local/v1/sessions/{sid}/responses", json={"question_id": q, "display_label": "B", "seq": 5},
                     headers=h).status_code == 200
        stale = c.put(f"/local/v1/sessions/{sid}/responses", json={"question_id": q, "display_label": "C", "seq": 4},
                      headers=h)
        assert stale.status_code == 409 and stale.json()["code"] == "stale_update"
        assert c.put(f"/local/v1/sessions/{sid}/responses", json={"question_id": "Q9999", "display_label": "A"},
                     headers=h).status_code == 404  # cross-paper injection
        # move the clock past the deadline (the persisted high-water mark then also survives a rollback)
        later = datetime.now(timezone.utc) + timedelta(minutes=5)
        clock = app.state.clock
        clock.source = lambda: later
        clock.now()
        clock.source = lambda: datetime.now(timezone.utc) - timedelta(hours=1)  # system clock rolled back
        late = c.put(f"/local/v1/sessions/{sid}/responses", json={"question_id": qs[1]["question_id"],
                                                                  "display_label": "A", "seq": 6}, headers=h)
        assert late.status_code == 409
        rec = c.get(f"/local/v1/sessions/{sid}/receipt").json()["receipt"]
        assert rec["finalized_reason"] == "deadline" and rec["answered"] == 1 and rec["submitted_at"] == w1["end_at"]
        again = c.post(f"/local/v1/sessions/{sid}/submit", headers=h).json()["receipt"]
        assert again == rec  # duplicate submit returns the same receipt; never re-signed
        m = c.get("/local/v1/manifests", headers=op).json()["manifests"][0]
        assert m["manifest_sha256"] == rec["manifest_sha256"]
        assert "correct" not in json.dumps(m) and "stem" not in json.dumps(m)
        pub = ed25519_public_from_private(CentreCredential.load(released.creds[cid]).ed25519_private)
        ed25519_verify(pub, MANIFEST_LABEL, canonical_json(m["manifest"]), b64d(m["signature_b64"]))
        assert m["signature_verified"] is True
        # an altered stored manifest is reported, never silently accepted
        import sqlite3
        dbs = list((released.tmp / "local" / cid).rglob("*.sqlite3"))
        raw = sqlite3.connect(dbs[0])
        raw.execute("UPDATE manifests SET manifest_json=replace(manifest_json, '\"answered\":1', '\"answered\":2')")
        raw.commit()
        raw.close()
        assert c.get("/local/v1/manifests", headers=op).json()["manifests"][0]["signature_verified"] is False
