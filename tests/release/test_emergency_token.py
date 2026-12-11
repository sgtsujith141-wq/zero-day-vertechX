"""Phase 2 item 6: emergency offline-token release for an ONLINE centre whose central link fails before T.
Same rules as any offline token (quorum, T, centre + paper binding, <= 200 bytes); a reason is required and
recorded in the signed central audit chain."""

import json

import pytest

from backend.core.system import ServiceError
from offline_client.edge import EdgeError, release_locally, verify_bundle
from tests.harness import EXAM, build, to_state

ONLINE = "C001"  # build(…, 6, 2): C001–C004 online at release, C005–C006 offline


def _vb(env, cid):
    return verify_bundle(json.loads(env.bundle_path(cid).read_text()))


@pytest.fixture
def ready(tmp_path):
    return to_state(build(tmp_path, 6, 2), "RELEASE_READY")


def test_online_centre_needs_a_recorded_reason(ready):
    ready.after_T()
    with pytest.raises(ServiceError) as e:
        ready.system.issue_offline_token(EXAM, ONLINE)
    assert e.value.code == "emergency_reason_required"
    with pytest.raises(ServiceError):
        ready.system.issue_offline_token(EXAM, ONLINE, emergency_reason="short")


def test_emergency_token_releases_only_that_centre_after_T(ready):
    reason = "central link to C001 failed at T-4 min (router)"
    with pytest.raises(ServiceError) as e:  # before T: refused like any release
        ready.system.issue_offline_token(EXAM, ONLINE, emergency_reason=reason)
    assert e.value.code == "before_release_time"
    ready.after_T()
    t = ready.system.issue_offline_token(EXAM, ONLINE, emergency_reason=reason)
    assert t["emergency"] is True and t["raw_bytes"] <= 200 and t["encoded_bytes"] <= 200
    paper = release_locally(_vb(ready, ONLINE), ready.cred(ONLINE), t["token_b64"])
    assert paper.paper_id and paper.questions
    with pytest.raises(EdgeError):  # bound to C001: another centre's server refuses it
        release_locally(_vb(ready, "C002"), ready.cred("C002"), t["token_b64"])
    ev = [e for e in ready.system.audit.events("central-authority") if e.action == "release_offline_token_issued"]
    assert ev and ev[-1].centre_id == ONLINE and ev[-1].details["emergency"] is True
    assert ev[-1].details["reason"] == reason
    assert t["token_b64"] not in json.dumps([e.model_dump(mode="json") for e in ev])


def test_emergency_path_still_needs_quorum(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY", approvals=(1, 2))
    env.after_T()
    with pytest.raises(ServiceError) as e:
        env.system.issue_offline_token(EXAM, ONLINE, emergency_reason="central link failed before T")
    # two approvals never make the exam RELEASE_READY; every release path refuses with the precise reason
    assert e.value.code == "no_quorum" and env.system.state(EXAM).value == "DISTRIBUTED"


def test_offline_centres_need_no_reason(ready):
    ready.after_T()
    t = ready.system.issue_offline_token(EXAM, "C005")
    assert t["emergency"] is False


def test_online_release_with_two_approvals_is_no_quorum(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY", approvals=(1, 2))
    env.after_T()
    with pytest.raises(ServiceError) as e:
        env.system.release_online(EXAM, "C001")
    assert e.value.code == "no_quorum" and "2 of the required 3" in str(e.value)


def test_emergency_token_after_online_release_keeps_the_online_status(ready):
    ready.after_T()
    ready.system.release_online(EXAM, ONLINE)
    assert ready.system.centre_statuses(EXAM)[ONLINE] == "RELEASED_ONLINE"
    t = ready.system.issue_offline_token(EXAM, ONLINE, emergency_reason="central link flapping after T (test)")
    assert t["emergency"] is True
    assert ready.system.centre_statuses(EXAM)[ONLINE] == "RELEASED_ONLINE"  # not overwritten
    chans = {r["channel"] for r in ready.system.releases(EXAM) if r["centre_id"] == ONLINE}
    assert chans == {"online", "offline"}  # both recorded
