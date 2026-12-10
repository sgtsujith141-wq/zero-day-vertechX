"""Release evidence: token issuance is never treated as proof of decryption."""

import pytest
from fastapi.testclient import TestClient

from backend.forensics.models import ConfirmationStatus, ContextBinding, ReleaseStage, SyncStatus, VerificationStatus
from backend.integrity.audit import ChainWriter
from backend.schemas.models import AuditAction
from backend.security.keystore import new_signing
from tests.forensics.helpers import central_api, decrypt_details, emit_decrypt, local_app, reader, record
from tests.harness import EXAM, build, to_state


@pytest.fixture
def env(tmp_path):
    e = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    e.after_T()
    return e


def test_before_any_release(tmp_path):
    e = to_state(build(tmp_path, 6, 2), "DISTRIBUTED")
    rep = reader(e).release_evidence(EXAM)
    assert rep.counts["assigned"] == 6 and rep.counts["token_issued"] == 0
    assert {r.stage for r in rep.records} == {ReleaseStage.DISTRIBUTED}
    r = rep.records[0]
    assert r.paper_id and r.package_id and r.assignment_root_sha256 and r.assignment_leaf_sha256
    assert r.confirmation_status == ConfirmationStatus.UNCONFIRMED


def test_token_issuance_is_not_decryption(env):
    env.system.release_online(EXAM, "C001")
    env.system.issue_offline_token(EXAM, "C006")
    for cid, ch in (("C001", "online"), ("C006", "offline")):
        r = record(env, cid)
        assert r.token_issued and r.release_channels == [ch] and r.token_issued_at
        assert r.stage == ReleaseStage.DECRYPTION_UNCONFIRMED
        assert r.confirmation_status == ConfirmationStatus.UNCONFIRMED and r.event_id is None
        assert r.evidence_sources == ["frozen_assignment", "central_release_record"]
    rep = reader(env).release_evidence(EXAM)
    assert rep.counts["token_issued"] == 2 and rep.counts["decryption_confirmed"] == 0
    assert rep.counts["decryption_unconfirmed"] == 2
    chains = {c.chain_id: c for c in reader(env).audit_snapshot(EXAM).chains}
    assert chains["C006"].sync_status == SyncStatus.PENDING
    dash = env.system.dashboard(EXAM)
    assert dash["releases"] == {"online": 1, "offline": 1}  # unchanged legacy field
    assert dash["release_evidence"]["token_issued"] == 2 and dash["release_evidence"]["decryption_confirmed"] == 0


def test_real_local_server_events_confirm_online_and_offline(env):
    # issue before the API instance starts: one writer per central chain (single-writer design)
    tok = env.system.issue_offline_token(EXAM, "C005")["token_b64"]
    with TestClient(central_api(env)) as central:
        with local_app(env, "C002", central_client=central, sync_interval_s=0) as c:
            assert c.post("/local/v1/release/online").status_code == 200
            card = __import__("json").loads((env.tmp / "data" / "distribution" / EXAM /
                                             "C002.admit_cards.SYNTHETIC.json").read_text())[0]
            c.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]})
            assert c.post("/local/v1/sync").json()["status"] == "ok"
        r = record(env, "C002")
        assert r.confirmation_status == ConfirmationStatus.CONFIRMED
        assert r.context_binding == ContextBinding.FULL
        assert r.stage == ReleaseStage.SESSION_STARTED and r.session_started
        assert r.signer_id == "C002" and r.signer_key_id and r.signature_status == VerificationStatus.VERIFIED
        assert r.audit_chain_status == VerificationStatus.VERIFIED
        assert r.decryption_reported_at and r.decryption_received_at and r.event_sha256
        assert r.decryption_channel == "online"
        # offline: decrypted locally with no connectivity -> stays UNCONFIRMED centrally until sync
        with local_app(env, "C005", central_client=central, sync_interval_s=0) as c:
            c.post("/local/v1/connectivity", json={"online": False})
            assert c.post("/local/v1/release", json={"token_b64": tok, "channel": "sms"}).status_code == 200
            assert c.post("/local/v1/sync").json()["status"] == "offline"
            assert record(env, "C005").confirmation_status == ConfirmationStatus.UNCONFIRMED
            c.post("/local/v1/connectivity", json={"online": True})
            assert c.post("/local/v1/sync").json()["status"] == "ok"
        r = record(env, "C005")
        assert r.confirmation_status == ConfirmationStatus.CONFIRMED and r.decryption_channel == "sms"
        assert r.release_channels == ["offline"]


def test_forged_event_rejected_and_never_confirms(env):
    tok = env.system.issue_offline_token(EXAM, "C006")["token_b64"]
    forged = emit_decrypt(env, "C006", decrypt_details(env, "C006", token_b64=tok), key=new_signing("x").private)
    res = env.system.sync_audit(forged)
    assert res["rejected"] == 1 and res["accepted"] == 0
    assert record(env, "C006").confirmation_status == ConfirmationStatus.UNCONFIRMED


def test_forged_event_inserted_directly_into_db_is_invalid(env):
    """Bypassing ingest (e.g. raw DB tampering) still cannot create a confirmation."""
    tok = env.system.issue_offline_token(EXAM, "C006")["token_b64"]
    forged = emit_decrypt(env, "C006", decrypt_details(env, "C006", token_b64=tok), key=new_signing("x").private)
    env.system.audit._insert(forged[0], "2027-03-01T09:05:00Z")
    env.system.conn.commit()
    r = record(env, "C006")
    assert r.confirmation_status == ConfirmationStatus.REJECTED
    assert any("signature" in f for f in r.checks[0].failures)
    assert r.audit_chain_status == VerificationStatus.INVALID


def test_wrong_paper_event_from_real_centre_key_rejected(env):
    s = env.system
    tok = s.issue_offline_token(EXAM, "C006")["token_b64"]
    other = s._assignments(EXAM)["C001"].selected_paper_id
    evs = emit_decrypt(env, "C006", decrypt_details(env, "C006", token_b64=tok, paper_id=other))
    assert s.sync_audit(evs)["accepted"] == 1  # validly signed by C006 ...
    r = record(env, "C006")
    assert r.confirmation_status == ConfirmationStatus.REJECTED  # ... but contradicts the frozen assignment
    assert "paper does not match frozen assignment" in r.checks[0].failures
    assert r.anomalies


def test_wrong_package_or_token_context_rejected(env):
    s = env.system
    tok = s.issue_offline_token(EXAM, "C006")["token_b64"]
    evs = emit_decrypt(env, "C006", decrypt_details(env, "C006", token_b64=tok, package_id="PKG-C006-deadbeef"))
    s.sync_audit(evs)
    assert "package_id does not match frozen package context" in record(env, "C006").checks[0].failures
    tok5 = s.issue_offline_token(EXAM, "C005")["token_b64"]
    evs = emit_decrypt(env, "C005", decrypt_details(env, "C005", token_b64=tok))  # C006's token hash
    s.sync_audit(evs)
    r = record(env, "C005")
    assert r.confirmation_status == ConfirmationStatus.REJECTED
    assert "token hash does not match centrally issued token" in r.checks[0].failures
    assert tok5  # issued but not the one reported


def test_event_claiming_another_centre_does_not_confirm_it(env):
    s = env.system
    s.issue_offline_token(EXAM, "C005")
    events = []
    w = ChainWriter("centre", "C004", env.cred("C004").ed25519_private,
                    __import__("backend.security.primitives", fromlist=["x"]).ed25519_public_from_private(
                        env.cred("C004").ed25519_private), s.audit.head("C004"), events.append)
    w.append(EXAM, AuditAction.PACKAGE_DECRYPTED, centre_id="C005", details=decrypt_details(env, "C005"))
    assert s.sync_audit(events)["accepted"] == 1
    assert record(env, "C005").confirmation_status == ConfirmationStatus.UNCONFIRMED
    r4 = record(env, "C004")
    assert r4.confirmation_status == ConfirmationStatus.REJECTED
    assert "event not issued by this centre's chain" in r4.checks[0].failures


def test_duplicate_sync_single_confirmation(env):
    s = env.system
    tok = s.issue_offline_token(EXAM, "C006")["token_b64"]
    evs = emit_decrypt(env, "C006", decrypt_details(env, "C006", token_b64=tok))
    assert s.sync_audit(evs)["accepted"] == 1
    assert s.sync_audit(evs)["duplicates"] == 1
    r = record(env, "C006")
    assert r.confirmation_status == ConfirmationStatus.CONFIRMED and len(r.checks) == 1


def test_legacy_event_is_paper_only_without_invented_metadata(env):
    s = env.system
    s.issue_offline_token(EXAM, "C006")
    pid = s._assignments(EXAM)["C006"].selected_paper_id
    s.sync_audit(emit_decrypt(env, "C006", {"channel": "sms", "paper_id": pid, "questions": 90}))
    r = record(env, "C006")
    assert r.confirmation_status == ConfirmationStatus.CONFIRMED
    assert r.context_binding == ContextBinding.PAPER_ONLY


def test_local_clock_before_T_is_flagged_not_trusted(env):
    s = env.system
    tok = s.issue_offline_token(EXAM, "C006")["token_b64"]
    s.sync_audit(emit_decrypt(env, "C006", decrypt_details(env, "C006", token_b64=tok)))
    r = record(env, "C006")  # test clock: real wall time (2026) < T (2027); reported as an anomaly only
    assert r.confirmation_status == ConfirmationStatus.CONFIRMED
    assert any("precedes authorized release time" in a for a in r.anomalies)


def test_no_secrets_in_release_evidence(env):
    tok = env.system.issue_offline_token(EXAM, "C006")["token_b64"]
    env.system.sync_audit(emit_decrypt(env, "C006", decrypt_details(env, "C006", token_b64=tok)))
    text = reader(env).release_evidence(EXAM).model_dump_json()
    assert tok not in text and "stem" not in text and "correct_option" not in text
