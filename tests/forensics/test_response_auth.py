"""D044: M1 cryptographic approval verifier + authenticated CallerContext + signed assignment verification,
exercised against M3's REAL GhostResponse gateway. SKIPPED when M3 is not merged."""

from datetime import datetime, timedelta, timezone

import pytest

lr = pytest.importorskip("backend.leak_intelligence.response", reason="M3 GhostResponse not merged")

from backend.forensics.response_auth import (  # noqa: E402
    Ed25519ApprovalVerifier, RegisteredApprover, authenticated_caller, sign_approval)
from backend.forensics.integration import build_forensic_context  # noqa: E402
from backend.forensics.vault import Actor  # noqa: E402
from backend.leak_intelligence.brain.orchestrator import make_ghostbrain  # noqa: E402
from backend.leak_intelligence.response import ApprovalToken, make_ghostresponse  # noqa: E402
from backend.leak_intelligence.response.actions import (  # noqa: E402
    RESPONSE_POLICY_VERSION, ActionTier, ResponseActionRecord, utc_expiry_iso, utc_now_iso)
from backend.leak_intelligence.response.authorization import AuthorizationGateway  # noqa: E402
from backend.security.primitives import ed25519_generate  # noqa: E402
from tests.harness import EXAM, build, to_state  # noqa: E402

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def _ts(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def setup(tmp_path):
    sk, pk = ed25519_generate()
    other_sk, _ = ed25519_generate()
    verifier = Ed25519ApprovalVerifier([RegisteredApprover("officer-B", "security_authority", pk)])
    gb = make_ghostbrain(db_path=tmp_path / "gb.db", synthetic_mode=True)  # explicit: gateway test store only
    resp = make_ghostresponse(gb, approval_verifier=verifier)
    rec = ResponseActionRecord(
        action_id="RSP-1", incident_id="INC-1", exam_id=EXAM, action_type="NOTIFY_SECURITY_AUTHORITY",
        action_tier=ActionTier.CONDITIONAL_SECURITY, target_refs=("C001",), policy_version=RESPONSE_POLICY_VERSION,
        assessment_version=1, supporting_evidence_refs=("EV-1",), authorization_required="security_authority",
        preconditions=("human_review",), idempotency_key="idem-RSP-1", created_at=utc_now_iso(),
        expires_at=utc_expiry_iso(24), initiator_id="initiator-A", assignment_commitment="comm-1")
    resp.store.create_action(rec)
    yield {"sk": sk, "other_sk": other_sk, "verifier": verifier, "resp": resp, "rec": rec}
    gb.storage.close()


def _token(sk, **over):
    f = dict(approval_id="APP-1", incident_id="INC-1", exam_id=EXAM, action_id="RSP-1",
             action_type="NOTIFY_SECURITY_AUTHORITY", target_refs=("C001",), assessment_version=1,
             policy_version=RESPONSE_POLICY_VERSION, assignment_commitment="comm-1", approver_id="officer-B",
             approver_role="security_authority", issued_at=_ts(NOW), expires_at=_ts(NOW + timedelta(hours=1)))
    f.update(over)
    f["target_refs"] = tuple(f["target_refs"])
    proof = sign_approval(ApprovalToken(**f, proof_token="x").model_dump(mode="json"), sk)
    return ApprovalToken(**f, proof_token=proof)


def test_valid_signed_approval_passes_real_gateway_once(setup):
    gw = AuthorizationGateway(setup["resp"].store, setup["verifier"])
    caller = authenticated_caller("admin", "admin-1")
    tok = _token(setup["sk"])
    assert gw.verify_action_authorization(setup["rec"], caller=caller, approval=tok) == (True, "bound_approval_verified")
    ok, msg = gw.verify_action_authorization(setup["rec"], caller=caller, approval=tok)
    assert not ok and "replay" in msg


@pytest.mark.parametrize("case", ["wrong_key", "tampered_target", "unknown_approver", "role_mismatch",
                                  "expired", "future", "too_long", "garbage_proof"])
def test_forged_or_invalid_approvals_rejected(setup, case):
    v, sk = setup["verifier"], setup["sk"]
    if case == "wrong_key":
        tok = _token(setup["other_sk"])
    elif case == "tampered_target":
        tok = _token(sk).model_copy(update={"target_refs": ("C002",)})  # signature no longer covers it
    elif case == "unknown_approver":
        tok = _token(sk, approver_id="mallory")
    elif case == "role_mismatch":
        tok = _token(sk, approver_role="trustee")
    elif case == "expired":
        tok = _token(sk, issued_at=_ts(NOW - timedelta(hours=3)), expires_at=_ts(NOW - timedelta(hours=1)))
    elif case == "future":
        tok = _token(sk, issued_at=_ts(NOW + timedelta(hours=1)), expires_at=_ts(NOW + timedelta(hours=2)))
    elif case == "too_long":
        tok = _token(sk, expires_at=_ts(NOW + timedelta(days=3)))
    else:
        tok = _token(sk).model_copy(update={"proof_token": "AAAA"})
    ok, _ = v.verify(tok)
    assert not ok


def test_caller_context_only_for_authenticated_roles():
    c = authenticated_caller("investigator", "inv-1")
    assert c.authenticated and c.provenance.value == "verified_internal"
    for role in ("operator", "centre", "auditor", "anonymous"):
        with pytest.raises(PermissionError):
            authenticated_caller(role, "x")


def test_trustee_identities_registered_from_system(tmp_path):
    env = build(tmp_path, 2, 0)
    v = Ed25519ApprovalVerifier.from_system(env.system)
    t1 = env.system.trustees[1]
    assert v._approvers["T1"].public_key == t1.signing.public and v._approvers["T1"].role == "trustee"


def test_forensic_inputs_carry_signed_assignment_verification(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.system.release_online(EXAM, "C001")
    inp = build_forensic_context(env.system).forensic_inputs(EXAM, Actor("investigator", "i"))
    av = inp.assignment_verification
    assert av["signature_valid"] and av["recomputed_root_matches"] and av["all_valid"]
    assert set(av["proofs_valid"]) == {a.centre_id for a in inp.assignments}
