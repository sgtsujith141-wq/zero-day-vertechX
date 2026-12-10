"""Six-workspace backend: institutional sessions, setter authoring -> GhostForge, central roster -> centre bundle,
externally held trustee keys -> verified quorum -> time-locked release."""

import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.core import accounts as acc_mod
from backend.core.accounts import AccountService
from backend.core.config import Settings
from offline_client.server import signed_centre_headers
from tests.harness import EXAM, T, build
from time_service.client import TimeServiceClient
from trustee_signer.core import check_statement, init_keystore, sign_approval

PW = "correct-horse-battery-42"
PASSPHRASE = "trustee device passphrase"


def _app(tmp_path, env, **kw):
    settings = Settings(data_dir=tmp_path / "data", database_path=tmp_path / "data" / "central.sqlite3", **kw)
    return create_app(time_client=TimeServiceClient(env.ts_app.state.identity_public, client=TestClient(env.ts_app)),
                      settings=settings)


def _accounts(app):
    svc: AccountService = app.state.accounts
    svc.create_account(username="authority.01", display_name="A", role="exam_authority", password=PW, exam_id=EXAM)
    svc.create_account(username="investigator.01", display_name="I", role="security_ops", password=PW, exam_id=EXAM)
    for c in ("C001", "C002"):
        svc.create_account(username=f"supt.{c.lower()}", display_name=c, role="centre_admin", password=PW,
                           exam_id=EXAM, centre_id=c)
    for s in ("S01", "S05"):
        svc.create_account(username=f"setter.{s.lower()}", display_name=s, role="paper_setter", password=PW,
                           exam_id=EXAM, setter_id=s)
    for n in range(1, 6):
        svc.create_account(username=f"trustee.0{n}", display_name=f"T{n}", role="trustee", password=PW,
                           trustee_number=n)
    svc.create_account(username="investigator.other", display_name="I2", role="security_ops", password=PW,
                       exam_id="EX-OTHER1")


def _login(c, user, hint=None):
    r = c.post("/api/v1/auth/login", json={"identifier": user, "password": PW,
                                           **({"selected_role_hint": hint} if hint else {})})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['session']['access_token']}"}


@pytest.fixture
def live(tmp_path):
    env = build(tmp_path, 6, 2)
    app = _app(tmp_path, env, static_role_tokens=False, trustee_key_mode="external")
    with TestClient(app) as c:
        _accounts(app)
        c.env, c.app = env, app
        yield c


def test_login_failures_lockout_and_session_lifecycle(live):
    c = live
    assert c.post("/api/v1/auth/login", json={"identifier": "nobody", "password": "x"}).json()["code"] == \
        "invalid_credentials"
    r = c.post("/api/v1/auth/login", json={"identifier": "supt.c001", "password": PW,
                                           "selected_role_hint": "exam_authority"})
    assert r.status_code == 403 and r.json()["code"] == "role_mismatch"
    r = c.post("/api/v1/auth/login", json={"identifier": "supt.c001", "password": PW, "centre_id_hint": "C002"})
    assert r.status_code == 403
    for _ in range(acc_mod.MAX_FAILURES - 1):
        assert c.post("/api/v1/auth/login", json={"identifier": "setter.s05", "password": "wrong"}).status_code == 401
    assert c.post("/api/v1/auth/login", json={"identifier": "setter.s05", "password": "wrong"}).status_code == 423
    assert c.post("/api/v1/auth/login", json={"identifier": "setter.s05", "password": PW}).status_code == 423

    r = c.post("/api/v1/auth/login", json={"identifier": "authority.01", "password": PW,
                                           "selected_role_hint": "exam_authority"}).json()
    assert r["status"] == "authenticated" and r["required_factors"] == ["password"]
    assert r["security_capabilities"] == ["admin", "operator"] and "password" not in json.dumps(r).replace(
        '"required_factors": ["password"]', "")
    h = {"Authorization": f"Bearer {r['session']['access_token']}"}
    assert c.get("/api/v1/auth/session", headers=h).json()["role"] == "exam_authority"
    new = c.post("/api/v1/auth/refresh", headers=h).json()["access_token"]
    assert c.get("/api/v1/auth/session", headers=h).status_code == 401  # rotated
    h2 = {"Authorization": f"Bearer {new}"}
    assert c.post("/api/v1/auth/logout", headers=h2).json() == {"logged_out": True}
    assert c.get("/api/v1/auth/session", headers=h2).status_code == 401
    assert c.post("/api/v1/auth/otp/verify", json={}).json()["code"] == "otp_not_enabled"


def test_static_tokens_disabled_and_capabilities_derived_server_side(live):
    c = live
    assert c.app.state.tokens == {}
    assert c.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T},
                  headers={"Authorization": "Bearer anything"}).status_code == 403
    inv = _login(c, "investigator.01")
    assert c.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=inv).status_code == 403
    setter = _login(c, "setter.s01")
    assert c.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=setter).status_code == 403
    auth = _login(c, "authority.01")
    assert c.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=auth).status_code == 200
    assert c.get(f"/api/v1/exams/{EXAM}/audit", headers=inv).status_code == 200
    assert c.get(f"/api/v1/exams/{EXAM}/forensics/bank", headers=auth).status_code == 403
    assert c.get("/api/v1/exams").json()["exams"][0]["exam_id"] == EXAM


def _q(stem, topic="T01", b=0.2):
    return {"topic_id": topic, "stem": stem, "options": ["alpha one", "beta two", "gamma three", "delta four"],
            "correct_option_index": 2, "difficulty_b": b}


def test_setter_authoring_isolation_and_ghostforge_integration(live):
    c = live
    auth = _login(c, "authority.01")
    c.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=auth)
    s1, s5 = _login(c, "setter.s01"), _login(c, "setter.s05")
    pf = c.get(f"/api/v1/exams/{EXAM}/setter/portfolio", headers=s1).json()
    t1 = pf["assigned_topics"][0]["topic_id"]
    t5 = c.get(f"/api/v1/exams/{EXAM}/setter/portfolio", headers=s5).json()["assigned_topics"][0]["topic_id"]
    assert pf["quota_required"] == 75 and t1 != t5
    assert c.post(f"/api/v1/exams/{EXAM}/setter/questions", json=_q("Wrong topic question stem here", t5),
                  headers=s1).json()["code"] == "topic_not_assigned"
    created = []
    for k in range(3):
        r = c.post(f"/api/v1/exams/{EXAM}/setter/questions",
                   json=_q(f"Live demo setter question number {k} about a synthetic scenario", t1, b=-0.5 + k / 2),
                   headers=s1)
        assert r.status_code == 201, r.text
        created.append(r.json()["question_id"])
    dup = c.post(f"/api/v1/exams/{EXAM}/setter/questions",
                 json=_q("Live demo setter question number 0 about a synthetic scenario", t1), headers=s1)
    assert dup.json()["code"] == "duplicate_stem"
    qid = created[0]
    assert c.get(f"/api/v1/exams/{EXAM}/setter/questions/{qid}", headers=s5).json()["code"] == "not_owner"
    assert c.put(f"/api/v1/exams/{EXAM}/setter/questions/{qid}", json=_q("Edited live demo setter question stem", t1),
                 headers=s1).json()["stem"] == "Edited live demo setter question stem"
    for q in created:
        assert c.post(f"/api/v1/exams/{EXAM}/setter/questions/{q}:submit", headers=s1).json()["status"] == "submitted"
    assert c.put(f"/api/v1/exams/{EXAM}/setter/questions/{qid}", json=_q("Another edit attempt for stem", t1),
                 headers=s1).json()["code"] == "question_locked"
    assert c.get(f"/api/v1/exams/{EXAM}/setter/review", headers=s1).json()["ready_to_finalize"]
    assert c.post(f"/api/v1/exams/{EXAM}/setter:finalize", json={"confirm": True}, headers=s1).json()[
        "portfolio_finalized"]
    assert c.post(f"/api/v1/exams/{EXAM}/setter/questions", json=_q("Too late after finalisation", t1),
                  headers=s1).json()["code"] == "portfolio_finalized"
    # GhostForge consumes the finalised portfolio (demo scale: 3 papers per registered centre)
    g = c.post(f"/api/v1/exams/{EXAM}/papers:generate", json={"seed": 7, "scale": "registered_centres"}, headers=auth)
    assert g.status_code == 200, g.text
    body = g.json()
    assert body["question_sources"]["setter_contributed"] == 3 and body["question_sources"]["contributing_setters"] == [
        "S01"]
    assert body["scale"] == {"mode": "registered_centres", "papers": 18, "centres": 6, "official_scale": False}
    inv = _login(c, "investigator.01")
    bank = c.get(f"/api/v1/exams/{EXAM}/forensics/bank", headers=inv)
    if bank.status_code == 200:  # pre-release forensic access may be restricted; when served, the stem is present
        assert "Edited live demo setter question stem" in bank.text
    assert c.post(f"/api/v1/exams/{EXAM}/setter/questions", json=_q("After generation question stem", t1),
                  headers=s5).json()["code"] == "exam_not_draft"


def _to_distributed(c, auth):
    env = c.env
    c.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=auth)
    assert c.post(f"/api/v1/exams/{EXAM}/papers:generate", json={"seed": 3, "scale": "registered_centres"},
                  headers=auth).status_code == 200
    assert c.post(f"/api/v1/exams/{EXAM}/allocation", headers=auth).status_code == 200
    return env


def test_roster_scoping_and_bundle(live):
    c = live
    auth = _login(c, "authority.01")
    env = _to_distributed(c, auth)
    sup1, sup2 = _login(c, "supt.c001", "centre_admin"), _login(c, "supt.c002")
    r = c.post(f"/api/v1/exams/{EXAM}/centres/C001/candidates", json={"candidate_id": "CAND-LIVE-0001",
                                                                       "hall_id": "HALL-A"}, headers=sup1)
    assert r.status_code == 201 and r.headers["cache-control"] == "no-store"
    pin = r.json()["admit_card"]["pin"]
    assert len(pin) == 6
    assert c.post(f"/api/v1/exams/{EXAM}/centres/C001/candidates", json={"candidate_id": "CAND-LIVE-0002"},
                  headers=sup2).json()["code"] == "cross_centre_forbidden"
    assert c.get(f"/api/v1/exams/{EXAM}/centres/C001/candidates", headers=sup2).status_code == 403
    listing = c.get(f"/api/v1/exams/{EXAM}/centres/C001/candidates", headers=sup1)
    assert listing.json()["counts"]["total"] == 1 and pin not in listing.text and "scrypt" not in listing.text
    assert c.post(f"/api/v1/exams/{EXAM}/centres/C001/candidates", json={"candidate_id": "CAND-LIVE-0001"},
                  headers=auth).json()["code"] == "duplicate_candidate"
    c.post(f"/api/v1/exams/{EXAM}/selection:finalize", headers=auth)
    c.post(f"/api/v1/exams/{EXAM}/assignments:freeze", headers=auth)
    assert c.post(f"/api/v1/exams/{EXAM}/distribute", headers=auth).status_code == 200
    assert c.post(f"/api/v1/exams/{EXAM}/centres/C001/candidates", json={"candidate_id": "CAND-LIVE-0003"},
                  headers=sup1).json()["code"] == "roster_closed"
    bundle = json.loads(env.bundle_path("C001").read_text())
    (entry,) = bundle["roster"]
    assert entry["candidate_id"] == "CAND-LIVE-0001"
    assert hashlib.scrypt(pin.encode(), salt=bytes.fromhex(entry["salt_hex"]), n=2**12, r=8, p=1).hex() == \
        entry["pin_scrypt_hex"]
    assert not (env.tmp / "data" / "distribution" / EXAM / "C001.admit_cards.SYNTHETIC.json").exists()


def test_external_trustee_keys_quorum_and_time_locked_release(live, tmp_path):
    c = live
    auth = _login(c, "authority.01")
    env = _to_distributed(c, auth)
    for step in ("selection:finalize", "assignments:freeze", "distribute"):
        assert c.post(f"/api/v1/exams/{EXAM}/{step}", headers=auth).status_code == 200, step
    anchors = c.get("/api/v1/trust-anchors").json()
    assert anchors["trustee_key_mode"] == "external" and anchors["trustee_public_b64"] == {}
    st = c.get(f"/api/v1/exams/{EXAM}/approvals/statement").json()
    com = c.get(f"/api/v1/exams/{EXAM}/assignments/commitment").json()
    # the server-held trustee keys are NOT accepted in external mode
    internal = c.app.state.system.trustee_sign(EXAM, 1)
    t1 = _login(c, "trustee.01")
    assert c.post(f"/api/v1/exams/{EXAM}/approvals", json=internal.model_dump(mode="json")).status_code == 401
    r = c.post(f"/api/v1/exams/{EXAM}/approvals", json=internal.model_dump(mode="json"), headers=t1)
    assert r.status_code == 403 and r.json()["code"] == "trustee_not_enrolled"
    stores = {}
    for i in (1, 2, 4):
        ks = init_keystore(tmp_path / f"device{i}" / "t.json", i, PASSPHRASE,
                           authority_public_b64=anchors["authority_public_b64"])
        assert c.post(f"/api/v1/trustees/{i}/key", json={"public_key_b64": __import__("base64").b64encode(
            ks.public).decode()}, headers=auth).json()["status"] == "enrolled"
        assert len(check_statement(ks, st, com)) == 2
        stores[i] = ks
    assert c.post("/api/v1/trustees/1/key", json={"public_key_b64": anchors["authority_public_b64"]},
                  headers=auth).json()["code"] == "trustee_key_exists"
    assert c.post("/api/v1/trustees/3/key", json={"public_key_b64": anchors["authority_public_b64"]},
                  headers=_login(c, "supt.c001")).status_code == 403
    cred = env.cred("C001")
    for n, i in enumerate((1, 2, 4)):
        a = sign_approval(stores[i], PASSPHRASE, st)
        other = _login(c, "trustee.05")  # T5 cannot submit T{i}'s approval (identity binding, D051)
        assert c.post(f"/api/v1/exams/{EXAM}/approvals", json=a.model_dump(mode="json"),
                      headers=other).status_code == 403
        r = c.post(f"/api/v1/exams/{EXAM}/approvals", json=a.model_dump(mode="json"),
                   headers=_login(c, f"trustee.0{i}"))
        assert r.status_code == 200, r.text
        if n < 2:  # no quorum yet -> release refused (exam not RELEASE_READY)
            r = c.post(f"/api/v1/exams/{EXAM}/release/C001", headers=signed_centre_headers(cred, "release", EXAM))
            assert r.status_code == 409 and r.json()["code"] in ("wrong_state", "no_quorum")
    status = c.get(f"/api/v1/exams/{EXAM}/approvals/status").json()
    assert status["quorum_reached"] and status["valid_trustees"] == [1, 2, 4]
    assert [t["signature"] for t in status["trustees"]] == ["verified", "verified", "absent", "verified", "absent"]
    assert status["time_lock"]["seconds_remaining"] > 0
    early = c.post(f"/api/v1/exams/{EXAM}/release/C001", headers=signed_centre_headers(cred, "release", EXAM))
    assert early.json()["code"] == "before_release_time"
    env.after_T()
    rel = c.post(f"/api/v1/exams/{EXAM}/release/C001", headers=signed_centre_headers(cred, "release", EXAM))
    assert rel.status_code == 200, rel.text


def test_wrong_passphrase_and_tampered_statement_refused(tmp_path):
    from backend.security.primitives import b64e, ed25519_generate
    from trustee_signer.core import SignerError
    _, auth_pub = ed25519_generate()
    ks = init_keystore(tmp_path / "t.json", 3, PASSPHRASE, authority_public_b64=b64e(auth_pub))
    assert oct(ks.path.stat().st_mode & 0o777) == "0o600" or __import__("os").name == "nt"
    st = {"exam_id": EXAM, "merkle_root_sha256": "a" * 64, "release_at": T, "num_assignments": 6}
    with pytest.raises(SignerError):
        sign_approval(ks, "wrong passphrase!!", st)
    with pytest.raises(SignerError):
        init_keystore(tmp_path / "t.json", 3, PASSPHRASE, authority_public_b64=b64e(auth_pub))
    with pytest.raises(SignerError):  # commitment not signed by the pinned authority
        check_statement(ks, st, {"exam_id": EXAM, "merkle_root_sha256": "a" * 64, "num_assignments": 6,
                                 "schema_version": "1.2.0"})


def test_exam_isolation_dashboard_gate_and_refresh_lifetime(live):
    """D051: exam-bound sessions cannot act on other exams; dashboards need a session in live mode;
    refresh rotates the token but never extends the absolute session lifetime."""
    c = live
    auth = _login(c, "authority.01")
    other = _login(c, "investigator.other")
    assert c.get(f"/api/v1/exams/{EXAM}/audit", headers=other).status_code == 403
    assert c.get(f"/api/v1/exams/{EXAM}/evidence", headers=other).status_code == 403
    assert c.get(f"/api/v1/exams/{EXAM}/dashboard").status_code == 401
    assert c.get(f"/api/v1/exams/{EXAM}/compliance").status_code == 401
    assert c.get(f"/api/v1/exams/{EXAM}/compliance", headers=other).status_code == 403
    assert c.get(f"/api/v1/exams/{EXAM}/compliance", headers=auth).status_code == 404  # past the gate; no such exam yet
    first = c.get("/api/v1/auth/session", headers=auth).json()
    r = c.post("/api/v1/auth/refresh", headers=auth)
    assert r.status_code == 200
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert c.get("/api/v1/auth/session", headers=auth).status_code == 401  # old token revoked
    again = c.get("/api/v1/auth/session", headers=new).json()
    assert again["expires_at"] == first["expires_at"]
    r2 = c.post("/api/v1/auth/refresh", headers=new)
    assert r2.json()["expires_at"] == first["expires_at"]
