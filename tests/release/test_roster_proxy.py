"""D055: the superintendent signs in ONCE (centre-local account). The centre server proxies roster calls to
central as centre-signed requests whose action names the operator and binds the exact request body."""

import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings
from backend.core.system import roster_action
from offline_client.local_auth import LocalAuth, LocalClock
from offline_client.server import create_local_app, signed_centre_headers
from tests.harness import EXAM, T, build
from time_service.client import TimeServiceClient

PW = "correct horse battery"


@pytest.fixture
def env(tmp_path):
    e = build(tmp_path, 3, 1)
    e.system.create_exam(EXAM, T, synthetic=True)
    return e


@pytest.fixture
def central(env):
    api = create_app(time_client=TimeServiceClient(env.ts_app.state.identity_public, client=TestClient(env.ts_app)),
                     settings=Settings(data_dir=env.tmp / "data", database_path=env.tmp / "data" / "central.sqlite3"))
    with TestClient(api) as c:
        yield c


def _centre(env, central, cid="C001", user="supt.c001.local"):
    d = env.tmp / "local" / cid
    app = create_local_app(None, env.creds[cid], d, central_client=central, exam_id=EXAM, sync_interval_s=0)
    db = sqlite3.connect(str(d / "local.sqlite3"))
    lock = threading.RLock()
    LocalAuth(db, lock, LocalClock(db, lock)).add_operator(user, PW)
    db.close()
    c = TestClient(app, headers={"X-GP-Request": "1"})
    return c


def test_one_sign_in_registers_and_lists_candidates_via_central(env, central):
    with _centre(env, central) as c:
        assert c.post("/local/v1/roster", json={"candidate_id": "CAND-0001"}).status_code == 401  # not signed in
        assert c.post("/local/v1/operator/login", json={"username": "supt.c001.local", "password": PW}).status_code == 200
        r = c.post("/local/v1/roster", json={"candidate_id": "CAND-0001", "hall_id": "HALL-A"})
        assert r.status_code == 201, r.text
        assert "no-store" in r.headers["cache-control"]
        card = r.json()["admit_card"]
        assert card["candidate_id"] == "CAND-0001" and len(card["pin"]) == 6
        lst = c.get("/local/v1/roster").json()
        assert [x["candidate_id"] for x in lst["candidates"]] == ["CAND-0001"]
        assert "pin" not in str(lst).lower().replace("pin_", "")  # list never carries PINs
        # the centre's local audit names the operator; the PIN is never logged
        local_audit = c.get("/local/v1/audit").json()["events"]
        assert any(e["details"].get("operator") == "supt.c001.local" for e in local_audit)
        assert card["pin"] not in str(local_audit)
    # central attributes the request to centre + operator
    actions = [e.details.get("action", "") for e in env.system.audit.events("central-authority")]
    assert any(a.startswith("roster_register:supt.c001.local:") for a in actions)
    assert card["pin"] not in str(actions)


def _direct(central, env, cid, path_cid, action, body, operator="supt.c001.local"):
    h = {**signed_centre_headers(env.cred(cid), action, EXAM), "X-Centre-Operator": operator}
    return central.post(f"/api/v1/exams/{EXAM}/centres/{path_cid}/roster:centre", json=body, headers=h), h


def test_signature_binds_body_operator_centre_and_nonce(env, central):
    body = {"candidate_id": "CAND-0002", "hall_id": None, "terminal_id": None}
    ok_action = roster_action("register", "supt.c001.local", body)
    # body swapped after signing -> rejected
    r, _ = _direct(central, env, "C001", "C001", ok_action, {**body, "candidate_id": "CAND-9999"})
    assert r.status_code == 403
    # operator name swapped after signing -> rejected
    r, _ = _direct(central, env, "C001", "C001", ok_action, body, operator="someone.else")
    assert r.status_code == 403
    # another centre's key cannot act for C001
    r, _ = _direct(central, env, "C002", "C001", roster_action("register", "supt.c001.local", body), body)
    assert r.status_code == 403
    # genuine request works once; replaying its exact headers is refused
    r, h = _direct(central, env, "C001", "C001", ok_action, body)
    assert r.status_code == 201, r.text
    again = central.post(f"/api/v1/exams/{EXAM}/centres/C001/roster:centre", json=body, headers=h)
    assert again.status_code == 403
    # no headers at all
    assert central.post(f"/api/v1/exams/{EXAM}/centres/C001/roster:centre", json=body).status_code == 422


def test_unnamed_operator_token_cannot_manage_roster(env, central):
    with _centre(env, central) as c:
        tok = (env.tmp / "local" / "C001" / "operator_token").read_text().strip()
        r = c.post("/local/v1/roster", json={"candidate_id": "CAND-0003"}, headers={"X-Operator-Token": tok})
        assert r.status_code == 403  # roster changes must be attributable to a named superintendent


def test_offline_centre_gets_a_clear_message(env, central):
    with _centre(env, central) as c:
        c.post("/local/v1/operator/login", json={"username": "supt.c001.local", "password": PW})
        c.post("/local/v1/connectivity", json={"online": False})
        r = c.post("/local/v1/roster", json={"candidate_id": "CAND-0004"})
        assert r.status_code == 503 and "offline" in r.json()["detail"]
