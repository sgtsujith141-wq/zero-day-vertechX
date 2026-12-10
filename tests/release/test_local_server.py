"""JEE-style local exam server: release, sessions, shuffling, no-store, recovery, audit sync."""

import json

import pytest

from tests.secret_files import assert_owner_only
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings
from backend.integrity.audit import verify_chain
from backend.schemas.models import AuditEvent
from backend.security.primitives import b64d
from offline_client.server import create_local_app
from tests.harness import EXAM, build, to_state
from time_service.client import TimeServiceClient


@pytest.fixture
def released(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    return env


def _cards(env, cid):
    return json.loads((env.tmp / "data" / "distribution" / EXAM / f"{cid}.admit_cards.SYNTHETIC.json").read_text())


def _local(env, cid, *, operator=True, **kw):
    app = create_local_app(env.bundle_path(cid), env.creds[cid], env.tmp / "local" / cid, **kw)
    headers = {"X-Operator-Token": app.state.operator_token_path.read_text().strip()} if operator else {}
    headers["X-GP-Request"] = "1"  # the portal sends this on every request (cookie CSRF guard, D051)
    return TestClient(app, headers=headers)


def test_operator_functions_require_operator_token(released):
    cid = "C004"  # an ONLINE centre: the emergency offline path needs a recorded reason
    tok = released.system.issue_offline_token(EXAM, cid, emergency_reason="test: central link failed before T")["token_b64"]
    with _local(released, cid, operator=False) as c:
        for method, path, kw in (("post", "/local/v1/release", {"json": {"token_b64": tok}}),
                                 ("post", "/local/v1/release/online", {}), ("get", "/local/v1/responses", {}),
                                 ("post", "/local/v1/connectivity", {"json": {"online": False}}),
                                 ("get", "/local/v1/audit", {}), ("post", "/local/v1/sync", {})):
            assert getattr(c, method)(path, **kw).status_code == 401, path
            assert getattr(c, method)(path, headers={"X-Operator-Token": "guess"}, **kw).status_code == 401, path
        assert c.get("/local/v1/status").json()["paper_in_memory"] is False  # nothing was released
    op = (released.tmp / "local" / cid / "operator_token")
    assert_owner_only(op)


def test_offline_release_sessions_and_shuffle(released):
    cid = "C005"
    tok = released.system.issue_offline_token(EXAM, cid)["token_b64"]
    with _local(released, cid) as c:
        assert c.get("/local/v1/status").json()["paper_in_memory"] is False
        assert c.post("/local/v1/release", json={"token_b64": "A" * 132, "channel": "sms"}).status_code == 403
        r = c.post("/local/v1/release", json={"token_b64": tok, "channel": "sms"})
        assert r.status_code == 200 and r.json()["questions"] == 90
        card = _cards(released, cid)[0]
        wrong = "000001" if card["pin"] != "000001" else "000002"
        assert c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": wrong}).status_code == 403
        sid = c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]}).json()["session_id"]
        view = c.get(f"/local/v1/sessions/{sid}/paper")
        assert view.headers["cache-control"].startswith("no-store")
        qs = view.json()["questions"]
        assert len(qs) == 90 and all("_orig" not in o for q in qs for o in q["options"])
        assert "correct_option" not in view.text and "difficulty" not in view.text
        # answer the first question with display label A, verify mapping back to the ORIGINAL label
        q0 = qs[0]
        assert c.put(f"/local/v1/sessions/{sid}/responses", json={"question_id": q0["question_id"],
                                                                  "display_label": "A"}).json()["saved"]
        orig = next(o for o in released.system._bank(EXAM)[q0["question_id"]].content.options
                    if o.text == q0["options"][0]["text"]).label.value
        exported = c.get("/local/v1/responses").json()["responses"]
        assert exported == [{"candidate_id": card["candidate_id"], "question_id": q0["question_id"], "label": orig}]
        # second candidate sees a different order (independent shuffle)
        card2 = _cards(released, cid)[1]
        sid2 = c.post("/local/v1/sessions", json={"candidate_id": card2["candidate_id"], "pin": card2["pin"]}).json()["session_id"]
        assert [q["question_id"] for q in c.get(f"/local/v1/sessions/{sid2}/paper").json()["questions"]] != \
            [q["question_id"] for q in qs]
        # order-dependent options ("All of the above") are never shuffled
        for q in qs:
            texts = [o["text"] for o in q["options"]]
            if any("All of the above" in t for t in texts):
                assert texts[3] == "All of the above"


def test_restart_recovers_sessions_and_paper_without_plaintext_on_disk(released):
    cid = "C006"
    tok = released.system.issue_offline_token(EXAM, cid)["token_b64"]
    card = _cards(released, cid)[0]
    with _local(released, cid) as c:
        c.post("/local/v1/release", json={"token_b64": tok})
        sid = c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]}).json()["session_id"]
        q = c.get(f"/local/v1/sessions/{sid}/paper").json()["questions"][5]
        c.put(f"/local/v1/sessions/{sid}/responses", json={"question_id": q["question_id"], "display_label": "B"})
    # no plaintext stem on disk
    disk = b"".join(p.read_bytes() for p in (released.tmp / "local" / cid).iterdir())
    assert b"Placeholder stem" not in disk
    with _local(released, cid) as c:  # restart
        # D051 (§11 server-restart recovery): the persisted release token re-decrypts the paper locally;
        # the examination window is unchanged by the restart.
        st = c.get("/local/v1/status").json()
        assert st["paper_in_memory"] is True and st["previously_released"]["channel"] == "manual"
        window = st["exam_window"]
        r = c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]}).json()
        assert r == {"session_id": sid, "resumed": True}
        assert c.post("/local/v1/release", json={"token_b64": tok}).status_code == 200  # idempotent re-release
        assert c.get("/local/v1/status").json()["exam_window"] == window
        again = c.get(f"/local/v1/sessions/{sid}/paper").json()["questions"]
        assert again[5]["question_id"] == q["question_id"]  # same order after recovery
        assert next(x for x in again if x["question_id"] == q["question_id"])["answered"]


def test_online_release_and_audit_sync_after_reconnection(released):
    s = released.system
    api = create_app(time_client=TimeServiceClient(released.ts_app.state.identity_public,
                                                   client=TestClient(released.ts_app)),
                     settings=Settings(data_dir=released.tmp / "data",
                                       database_path=released.tmp / "data" / "central.sqlite3"))
    with TestClient(api) as central:
        cid = "C002"
        with _local(released, cid, central_client=central, sync_interval_s=0) as c:
            r = c.post("/local/v1/release/online")
            assert r.status_code == 200, r.text
            c.post("/local/v1/connectivity", json={"online": False})
            card = _cards(released, cid)[0]
            sid = c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]}).json()["session_id"]
            for q in c.get(f"/local/v1/sessions/{sid}/paper").json()["questions"][:3]:
                c.put(f"/local/v1/sessions/{sid}/responses", json={"question_id": q["question_id"], "display_label": "C"})
            assert c.post("/local/v1/sync").json()["status"] == "offline"
            assert c.get("/local/v1/status").json()["unsynced_audit_events"] > 0
            c.post("/local/v1/connectivity", json={"online": True})
            first = c.post("/local/v1/sync").json()
            assert first["status"] == "ok" and first["central"]["rejected"] == 0
            assert c.post("/local/v1/sync").json()["status"] == "up_to_date"
            local_events = [AuditEvent.model_validate(e) for e in c.get("/local/v1/audit").json()["events"]]
        # central holds an identical, verifiable copy of the centre chain
        central_events = s.audit.events(cid)
        assert [e.event_sha256 for e in central_events] == [e.event_sha256 for e in local_events]
        assert all(e.received_at for e in central_events)
        assert verify_chain(central_events, b64d(s.centre(cid).ed25519_verify_key_b64)).ok
        assert s.audit.ingest(local_events).duplicates == len(local_events)  # repeated sync is harmless
