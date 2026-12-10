"""GhostLock online release: gates, idempotency, cross-centre isolation, fail-closed time service."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.core.system import Conflict, Forbidden, Unavailable
from backend.schemas.token_codec import to_base64
from backend.security.primitives import b64e, ed25519_sign
from backend.core.system import CENTRE_REQUEST_LABEL, centre_request_message
from offline_client.edge import EdgeError, release_locally, verify_bundle
from tests.harness import EXAM, build, to_state
from time_service.client import TimeServiceClient


@pytest.fixture
def ready(tmp_path):
    return to_state(build(tmp_path, 6, 2), "RELEASE_READY")


def _vb(env, cid):
    return verify_bundle(json.loads(env.bundle_path(cid).read_text()))


def test_no_release_before_T_even_with_quorum(ready):
    with pytest.raises(Conflict) as e:
        ready.system.release_online(EXAM, "C001")
    assert e.value.code == "before_release_time"
    with pytest.raises(Conflict):
        ready.system.issue_offline_token(EXAM, "C005")


def test_no_release_without_quorum(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY", approvals=(1, 2))
    assert env.system.state(EXAM).value == "DISTRIBUTED"
    env.after_T()
    with pytest.raises(Conflict):
        env.system.release_online(EXAM, "C001")
    env.system.submit_approval(env.system.trustee_sign(EXAM, 4, approve=False))  # a rejection never counts
    assert env.system.state(EXAM).value == "DISTRIBUTED"
    r = env.system.submit_approval(env.system.trustee_sign(EXAM, 5))
    assert r["quorum_reached"] and r["valid_approvals"] == [1, 2, 5]


def test_duplicate_and_forged_approvals(ready):
    s = ready.system
    a1 = s.approvals(EXAM)[0]
    assert s.submit_approval(a1)["duplicate"] is True
    forged = a1.model_copy(update={"trustee_id": 4})
    with pytest.raises(Forbidden):
        s.submit_approval(forged)
    assert s.readiness(EXAM)["valid_trustee_approvals"] == [1, 2, 3]


def test_all_centres_release_online_and_decrypt_with_own_credential(ready):
    ready.after_T()
    s = ready.system
    for cid in sorted(ready.creds):
        tok = s.release_online(EXAM, cid)
        paper = release_locally(_vb(ready, cid), ready.cred(cid), to_base64(tok), channel="online")
        assert paper.paper_id == s._assignments(EXAM)[cid].selected_paper_id
        assert len(paper.questions) == 90
    assert s.state(EXAM).value == "RELEASED"


def test_cross_centre_token_and_credential_rejected(ready):
    ready.after_T()
    s = ready.system
    tok1 = to_base64(s.release_online(EXAM, "C001"))
    with pytest.raises(EdgeError):  # C001 token at C002 (with C002 credential)
        release_locally(_vb(ready, "C002"), ready.cred("C002"), tok1, channel="online")
    with pytest.raises(EdgeError):  # C002 credential cannot open C001's package
        vb = _vb(ready, "C001")
        vb.centre_id = "C002"
        release_locally(vb, ready.cred("C002"), tok1, channel="online")


def test_idempotent_retry_same_paper(ready):
    ready.after_T()
    s = ready.system
    a, b = s.release_online(EXAM, "C003"), s.release_online(EXAM, "C003")
    assert a == b
    row = s.conn.execute("SELECT count FROM releases WHERE centre_id='C003' AND channel='online'").fetchone()
    assert row[0] == 2


def test_time_service_outage_fails_closed(ready):
    ready.after_T()
    s = ready.system
    s.time = TimeServiceClient(ready.ts_app.state.identity_public, base_url="http://127.0.0.1:9", timeout=0.3)
    with pytest.raises(Unavailable):
        s.release_online(EXAM, "C001")
    assert s.readiness(EXAM)["gates"]["time_service"] == "unavailable"


def test_integrity_failure_blocks_release(ready):
    ready.after_T()
    s = ready.system
    tree = s._tree(EXAM)
    leaf = tree.leaves[0].model_copy(update={"paper_sha256": "9" * 64})
    from backend.integrity.merkle import MerkleTree
    s._trees[EXAM] = MerkleTree([leaf] + tree.leaves[1:])
    with pytest.raises(Conflict) as e:
        s.release_online(EXAM, tree.leaves[0].centre_id)
    assert e.value.code == "integrity_failure"


def _headers(env, cid, action="release", nonce="n" * 16, issued=None):
    from datetime import datetime, timezone
    issued = issued or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sig = ed25519_sign(env.cred(cid).ed25519_private, CENTRE_REQUEST_LABEL,
                       centre_request_message(action, EXAM, cid, nonce, issued))
    return dict(nonce=nonce, issued_at=issued, signature_b64=b64e(sig))


def test_centre_authentication(ready):
    s = ready.system
    h = _headers(ready, "C001")
    s.authenticate_centre("release", EXAM, "C001", **h)
    with pytest.raises(Forbidden):  # replay
        s.authenticate_centre("release", EXAM, "C001", **h)
    with pytest.raises(Forbidden):  # another centre's key
        s.authenticate_centre("release", EXAM, "C001", **_headers(ready, "C002", nonce="m" * 16))
    with pytest.raises(Forbidden):  # signed for a different action
        s.authenticate_centre("release", EXAM, "C001", **_headers(ready, "C001", action="package", nonce="k" * 16))
    with pytest.raises(Forbidden):  # stale
        s.authenticate_centre("release", EXAM, "C001", **_headers(ready, "C001", nonce="j" * 16,
                                                                    issued="2020-01-01T00:00:00Z"))
