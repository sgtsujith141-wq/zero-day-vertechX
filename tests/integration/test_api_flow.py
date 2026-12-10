"""HTTP API: role separation, centre-signed requests, lifecycle over the wire, no central-only leaks."""

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core.config import Settings
from backend.integrity import selection as sel
from backend.security.primitives import b64e, ed25519_sign
from offline_client.server import signed_centre_headers
from tests.harness import EXAM, T, build
from time_service.client import TimeServiceClient


@pytest.fixture
def api(tmp_path):
    env = build(tmp_path, 6, 2)
    app = create_app(time_client=TimeServiceClient(env.ts_app.state.identity_public, client=TestClient(env.ts_app)),
                     settings=Settings(data_dir=tmp_path / "data", database_path=tmp_path / "data" / "central.sqlite3"))
    with TestClient(app) as c:
        tok = app.state.tokens
        c.env = env
        c.h = {r: {"Authorization": f"Bearer {tok[r]}"} for r in tok}
        yield c


def test_roles_enforced(api):
    assert api.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}).status_code == 401
    assert api.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=api.h["operator"]).status_code == 403
    assert api.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=api.h["admin"]).status_code == 200
    assert api.get(f"/api/v1/exams/{EXAM}/forensics/bank", headers=api.h["admin"]).status_code == 403
    assert api.get(f"/api/v1/exams/{EXAM}/audit").status_code == 401


def test_full_flow_over_http(api):
    env, h = api.env, api.h
    assert api.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=h["admin"]).json()["state"] == "DRAFT"
    r = api.post(f"/api/v1/exams/{EXAM}/papers:synthetic", headers=h["admin"])
    assert r.status_code == 200 and r.json()["data_source"] == "SYNTHETIC-FIXTURE"
    assert api.post(f"/api/v1/exams/{EXAM}/allocation", headers=h["admin"]).status_code == 200
    # superintendent: signed view + signed choice
    cred = env.cred("C001")
    v = api.get(f"/api/v1/exams/{EXAM}/selection/C001", headers=signed_centre_headers(cred, "selection_view", EXAM))
    assert v.status_code == 200 and "P0" not in v.text
    sig = b64e(ed25519_sign(cred.ed25519_private, sel.SELECTION_LABEL,
                            sel.selection_message(EXAM, "C001", "A", v.json()["label_commitment"])))
    assert api.post(f"/api/v1/exams/{EXAM}/selection/C001", json={"label": "A", "signature_b64": sig}).status_code == 200
    bad = api.get(f"/api/v1/exams/{EXAM}/selection/C001", headers=signed_centre_headers(env.cred("C002"), "selection_view", EXAM))
    assert bad.status_code == 403  # C002's headers cannot act for C001
    for step in ("selection:finalize", "assignments:freeze", "distribute"):
        assert api.post(f"/api/v1/exams/{EXAM}/{step}", headers=h["admin"]).status_code == 200, step
    bundle = api.get(f"/api/v1/exams/{EXAM}/packages/C001", headers=signed_centre_headers(cred, "package", EXAM))
    assert bundle.status_code == 200 and "correct_option" not in bundle.text and "setter_id" not in bundle.text
    proof = api.get(f"/api/v1/exams/{EXAM}/assignments/C001/proof", headers=signed_centre_headers(cred, "proof", EXAM)).json()
    assert api.post(f"/api/v1/exams/{EXAM}/assignments:verify-proof", json=proof).json()["valid"]
    st = api.get(f"/api/v1/exams/{EXAM}/approvals/statement").json()
    for i in (1, 2, 3):
        a = env.system.trustees[i].approve(EXAM, st["merkle_root_sha256"], st["release_at"], st["num_assignments"],
                                           signed_at="2027-03-01T08:00:00Z")
        r = api.post(f"/api/v1/exams/{EXAM}/approvals", json=a.model_dump(mode="json"))
        assert r.status_code == 200
    assert r.json()["quorum_reached"]
    early = api.post(f"/api/v1/exams/{EXAM}/release/C001", headers=signed_centre_headers(cred, "release", EXAM))
    assert early.status_code == 409 and early.json()["code"] == "before_release_time"
    rd = api.get(f"/api/v1/exams/{EXAM}/readiness").json()
    assert rd["state"] == "RELEASE_READY" and all(v in (True, "reachable") for v in rd["gates"].values())
    env.after_T()
    rel = api.post(f"/api/v1/exams/{EXAM}/release/C001", headers=signed_centre_headers(cred, "release", EXAM))
    assert rel.status_code == 200 and rel.json()["raw_bytes"] == 99
    replay_h = signed_centre_headers(cred, "release", EXAM)
    assert api.post(f"/api/v1/exams/{EXAM}/release/C001", headers=replay_h).status_code == 200
    assert api.post(f"/api/v1/exams/{EXAM}/release/C001", headers=replay_h).status_code == 403  # nonce replay
    assert api.post(f"/api/v1/exams/{EXAM}/release/C006/offline-token", headers=h["admin"] | {}).status_code == 200
    off = api.post(f"/api/v1/exams/{EXAM}/release/C005/offline-token?qr=true", headers=h["operator"]).json()
    assert off["encoded_bytes"] == 132 and off["qr_svg"].startswith("<svg")
    dash = api.get(f"/api/v1/exams/{EXAM}/dashboard").json()
    assert dash["data_source"].startswith("SYNTHETIC") and dash["releases"] == {"online": 1, "offline": 2}
    comp = api.get(f"/api/v1/exams/{EXAM}/compliance").json()
    by = {c["requirement_id"]: c for c in comp["checks"]}
    assert by["R08"]["status"] == "fail" and "not GhostForge" in by["R08"]["measured_value"]  # synthetic data never passes
    assert by["R21"]["status"] == "pass" and "Synthetic only" in by["R21"]["evidence"]  # D048 acceptance evidence
    assert by["R28"]["status"] == "pass"
    assert comp["overall_status"] in ("pending", "fail")
    fv = api.get(f"/api/v1/exams/{EXAM}/forensics/papers", headers=h["investigator"]).json()
    assert {p["status"] for p in fv["papers"]} == {"unselected", "selected", "released"}
    au = api.get(f"/api/v1/exams/{EXAM}/audit", headers=h["investigator"]).json()
    assert au["verification"]["central-authority"]["ok"]
    for ev in au["events"]:
        assert "token_b64" not in ev["details"] and "share" not in str(ev["details"]).lower()


def test_public_views_hide_central_only_data(api):
    env, h = api.env, api.h
    api.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=h["admin"])
    api.post(f"/api/v1/exams/{EXAM}/papers:synthetic", headers=h["admin"])
    for path in (f"/api/v1/exams/{EXAM}", f"/api/v1/exams/{EXAM}/dashboard", "/api/v1/centres",
                 f"/api/v1/exams/{EXAM}/readiness", "/api/v1/trust-anchors"):
        text = api.get(path).text
        for forbidden in ("correct_option", "difficulty", "setter_id", "private", "question_ids", "stem"):
            assert forbidden not in text, (path, forbidden)


def test_create_exam_with_past_release_time_says_why(api):
    """D053: a T the time service considers past is a clear 422 `release_in_past`, not an opaque 409.
    Reproduces the IST bug: a UTC wall-clock string read as local time lands ~5 h in the past."""
    past = "2027-03-01T03:00:00Z"  # harness clock starts at T-2h (T=09:00Z, now=07:00Z): 03:00Z is in the past
    r = api.post("/api/v1/exams", json={"exam_id": "EX-PAST01", "release_at": past}, headers=api.h["admin"])
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "release_in_past" and past in body["detail"] and "future" in body["detail"]
    # Nothing was created: a correct T afterwards still works.
    ok = api.post("/api/v1/exams", json={"exam_id": "EX-PAST01", "release_at": T}, headers=api.h["admin"])
    assert ok.status_code == 200 and ok.json()["state"] == "DRAFT"


@pytest.mark.parametrize("bad_id", ["EX-VERTECHX-14", "ex-demo01", "EX-A", "EXDEMO01", "EX-ABCDEFGHIJKLM"])
def test_create_exam_rejects_malformed_id_with_field_detail(api, bad_id):
    r = api.post("/api/v1/exams", json={"exam_id": bad_id, "release_at": T}, headers=api.h["admin"])
    assert r.status_code == 422
    assert any(e["loc"][-1] == "exam_id" for e in r.json()["detail"])
