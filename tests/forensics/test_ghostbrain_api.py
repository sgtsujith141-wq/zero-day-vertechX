"""D047: GhostBrain HTTP routes over the REAL ProductionGhostBrainService (M3) and M1 infrastructure.
SKIPPED when M3's production service is not merged."""

import json

import pytest

pytest.importorskip("backend.leak_intelligence.brain.production", reason="M3 production GhostBrain not merged")

from tests.forensics.test_forensic_api import _client  # noqa: E402
from tests.harness import EXAM, build, to_state  # noqa: E402

ROUTES = [("post", "/incidents"), ("get", "/incidents"), ("get", "/incidents/INC-0000"),
          ("post", "/incidents/INC-0000/correlate"), ("get", "/incidents/INC-0000/timeline"),
          ("get", "/incidents/INC-0000/assessments"), ("get", "/incidents/INC-0000/hypotheses"),
          ("get", "/incidents/INC-0000/recommendations"), ("post", "/incidents/INC-0000/reviews")]


def _env(tmp_path, released=True):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    if released:
        env.after_T()
        env.system.release_online(EXAM, "C001")
    return env


def _leak(env, leak_id="L-GB1", exam=EXAM, n=25):
    s = env.system
    paper = s._papers(EXAM)[s._assignments(EXAM)["C001"].selected_paper_id]
    bank = s._bank(EXAM)
    stems = [bank[q].content.stem for q in paper.question_ids[:n]]
    return {"leak_id": leak_id, "exam_id": exam, "received_at": "2027-03-01T10:00:00Z", "items": stems}, stems


def _upload(c, exam, obj, h):
    r = c.post(f"/api/v1/exams/{exam}/evidence", content=json.dumps(obj).encode(),
               headers=h | {"X-Declared-Media-Type": "application/json", "X-Original-Name": "leak.json"})
    assert r.status_code == 200, r.text[:300]
    return r.json()["evidence"]["evidence_id"]


def _incident(c, leak_id, h):
    r = c.post(f"/api/v1/exams/{EXAM}/incidents", json={"dedup_key": f"leak:{leak_id}", "summary": "suspected leak"},
               headers=h)
    assert r.status_code == 200, r.text[:300]
    return r.json()["incident_id"]


@pytest.fixture
def released(tmp_path):
    env = _env(tmp_path)
    c = _client(env)
    assert c.app.state.ghostbrain_status == "available"
    assert type(c.app.state.ghostbrain).__name__ == "ProductionGhostBrainService"
    return env, c


def test_unauthenticated_and_wrong_roles(released):
    _, c = released
    for m, p in ROUTES:
        url = f"/api/v1/exams/{EXAM}{p}"
        body = {} if m == "post" else None
        assert getattr(c, m)(url, **({"json": body} if body is not None else {})).status_code == 401, p
        assert getattr(c, m)(url, headers=c.h["operator"], **({"json": body} if body is not None else {})).status_code == 403, p
    for m, p in (("post", "/incidents"), ("post", "/incidents/INC-0000/correlate"), ("get", "/incidents/INC-0000/timeline"),
                 ("get", "/incidents/INC-0000/hypotheses"), ("get", "/incidents/INC-0000/assessments")):
        r = getattr(c, m)(f"/api/v1/exams/{EXAM}{p}", headers=c.h["admin"], **({"json": {}} if m == "post" else {}))
        assert r.status_code == 403, p  # investigator-only
    assert c.post(f"/api/v1/exams/{EXAM}/security-events", json={}, headers=c.h["admin"]).status_code == 403


def test_full_workflow_persistence_replay_review_and_redaction(released):
    env, c = released
    inv, adm = c.h["investigator"], c.h["admin"]
    leak, stems = _leak(env)
    ev = _upload(c, EXAM, leak, inv)
    iid = _incident(c, leak["leak_id"], inv)
    assert _incident(c, leak["leak_id"], inv) == iid  # idempotent create
    url = f"/api/v1/exams/{EXAM}/incidents/{iid}"
    r = c.post(url + "/correlate", json={"evidence_id": ev}, headers=inv)
    assert r.status_code == 200, r.text[:500]
    j = r.json()
    assert j["status"] == "accepted" and j["incident_id"] == iid and j["executed"] is False
    assert j["report"]["leak_id"] == leak["leak_id"] and j["source_evidence_id"] == ev and j["bundle_evidence_id"]
    assert not any(s in r.text for s in stems)  # matched content stays in the vaulted bundle
    # schema v1.2.0 (D046) through the GhostBrain route: heuristic scores only, never posteriors
    assert j["report"]["schema_version"] == "1.2.0" and j["report"]["score_kind"] == "heuristic_score"
    assert j["report"]["paper_attributions"] and all(
        a["score_kind"] == "heuristic_score" and a["heuristic_score"]["calibration_status"] == "uncalibrated"
        for a in j["report"]["paper_attributions"] + j["report"]["setter_attributions"])
    assert j["ranked_hypotheses"] and all(h["score_kind"] == "heuristic_score" and
                                          h["individual_guilt_established"] is False for h in j["ranked_hypotheses"])
    assert '"posterior"' not in r.text and "credible_interval" not in r.text

    full = c.get(url, headers=inv).json()
    n_entries = len(full["entries"])
    ref = [e for e in full["entries"] if e["entry_type"] == "evidence_ref"]
    meta = c.get(f"/api/v1/exams/{EXAM}/evidence/{ev}", headers=inv).json()
    assert ref and ref[0]["body"]["evidence_id"] == ev and ref[0]["body"]["sha256"] == meta["sha256"]
    assert c.get(url + "/timeline", headers=inv).json()["timeline"]
    assert c.get(url + "/assessments", headers=inv).status_code == 200
    assert isinstance(c.get(url + "/hypotheses", headers=inv).json()["ranked_hypotheses"], list)
    recs = c.get(url + "/recommendations", headers=adm).json()
    assert recs["executed"] is False and isinstance(recs["recommendations"], list)
    assert iid in [i["incident_id"] for i in c.get(f"/api/v1/exams/{EXAM}/incidents", headers=adm).json()["incidents"]]

    # replay: same evidence -> same incident, no duplicate entries
    r2 = c.post(url + "/correlate", json={"evidence_id": ev}, headers=inv)
    assert r2.status_code == 200 and r2.json()["incident_id"] == iid
    assert len(c.get(url, headers=inv).json()["entries"]) == n_entries

    # human review: idempotent; never executes anything
    rv = {"decision": "needs_more_evidence", "idempotency_key": "rev-1", "comment": "needs authority review"}
    a = c.post(url + "/reviews", json=rv, headers=adm).json()
    b = c.post(url + "/reviews", json=rv, headers=adm).json()
    assert a["created"] is True and b["created"] is False and a["sequence"] == b["sequence"] and a["executed"] is False
    assert c.post(url + "/reviews", json={**rv, "decision": "cancel_exam"}, headers=adm).status_code == 422
    assert c.post(url + "/reviews", json={**rv, "reviewer": "someone-else"}, headers=adm).status_code == 422

    # restart: a fresh API process on the same data dir sees the same persisted incident and timeline
    before = c.get(url + "/timeline", headers=inv).json()["timeline"]
    c.__exit__(None, None, None)
    c = _client(env)
    inv, adm = c.h["investigator"], c.h["admin"]
    assert c.app.state.ghostbrain_status == "available"
    assert c.get(url + "/timeline", headers=inv).json()["timeline"] == before
    assert c.post(url + "/reviews", json=rv, headers=adm).json()["created"] is False  # idempotent across restart

    # admin view is redacted: no correlation/assessment bodies, no question content
    red = c.get(url, headers=adm)
    rj = red.json()
    assert rj["redacted"] is True and {e["entry_type"] for e in rj["entries"]} <= {"recommendation", "human_review"}
    assert "correlation" in rj["entry_counts"] or "timeline" in rj["entry_counts"]
    for resp in (red, c.get(url + "/recommendations", headers=adm),
                 c.get(f"/api/v1/exams/{EXAM}/incidents", headers=adm)):
        assert not any(s in resp.text for s in stems) and "ranked_hypotheses" not in resp.text


def test_evidence_binding_substitution_and_scope(released):
    env, c = released
    inv, adm = c.h["investigator"], c.h["admin"]
    leak, _ = _leak(env, "L-GB2")
    ev = _upload(c, EXAM, leak, inv)
    iid = _incident(c, "L-GB2", inv)
    url = f"/api/v1/exams/{EXAM}/incidents/{iid}/correlate"
    # body cannot carry a substitute submission or identity
    assert c.post(url, json={"evidence_id": ev, "submission": {**leak, "items": ["x"] * 20}}, headers=inv).status_code == 422
    assert c.post(url, json={"evidence_id": ev, "actor": "admin"}, headers=inv).status_code == 422
    # unknown evidence id / incident from nowhere
    assert c.post(url, json={"evidence_id": "EV-doesnotexist"}, headers=inv).status_code in (404, 422)
    assert c.post(f"/api/v1/exams/{EXAM}/incidents/INC-nope0000/correlate", json={"evidence_id": ev},
                  headers=inv).status_code == 404
    # evidence for a different leak than the incident
    other, _ = _leak(env, "L-GB3")
    ev3 = _upload(c, EXAM, other, inv)
    r = c.post(url, json={"evidence_id": ev3}, headers=inv)
    assert r.status_code == 409 and r.json()["code"] == "incident_leak_mismatch"
    # stored bytes that are not a LeakSubmission, or claim another exam
    junk = _upload(c, EXAM, {"hello": "world"}, inv)
    assert c.post(url, json={"evidence_id": junk}, headers=inv).status_code == 422
    foreign_claim = _upload(c, EXAM, {**leak, "exam_id": "EX-OTHER1"}, inv)
    assert c.post(url, json={"evidence_id": foreign_claim}, headers=inv).status_code == 422
    # cross-exam evidence reference
    assert c.post("/api/v1/exams", json={"exam_id": "EX-OTHER1", "release_at": "2030-01-01T09:00:00Z"},
                  headers=adm).status_code == 200
    ev_other = _upload(c, "EX-OTHER1", {**leak, "exam_id": "EX-OTHER1"}, inv)
    assert c.post(url, json={"evidence_id": ev_other}, headers=inv).status_code == 404
    # derived artefact (vaulted bundle) is not an original submission
    ok = c.post(url, json={"evidence_id": ev}, headers=inv).json()
    assert c.post(url, json={"evidence_id": ok["bundle_evidence_id"]}, headers=inv).status_code == 422
    # cross-exam incident read
    assert c.get(f"/api/v1/exams/EX-OTHER1/incidents/{iid}", headers=inv).status_code == 404


def test_pre_release_requires_grant_for_this_incident(tmp_path):
    env = _env(tmp_path, released=False)
    c = _client(env)
    inv, adm = c.h["investigator"], c.h["admin"]
    leak, _ = _leak(env, "L-PRE")
    ev = _upload(c, EXAM, leak, inv)
    iid = _incident(c, "L-PRE", inv)
    other = _incident(c, "L-OTHERINC", inv)
    url = f"/api/v1/exams/{EXAM}/incidents/{iid}/correlate"
    r = c.post(url, json={"evidence_id": ev}, headers=inv)
    assert r.status_code == 403 and r.json()["code"] == "pre_release_restricted"
    g_other = c.post(f"/api/v1/exams/{EXAM}/forensics/early-access",
                     json={"incident_id": other, "reason": "investigating another incident", "minutes": 30},
                     headers=adm).json()["grant_id"]
    r = c.post(url, json={"evidence_id": ev}, headers=inv | {"X-Forensic-Grant": g_other})
    assert r.status_code == 403 and r.json()["code"] == "pre_release_restricted"
    g = c.post(f"/api/v1/exams/{EXAM}/forensics/early-access",
               json={"incident_id": iid, "reason": "credible pre-release leak report", "minutes": 30},
               headers=adm).json()["grant_id"]
    r = c.post(url, json={"evidence_id": ev}, headers=inv | {"X-Forensic-Grant": g})
    assert r.status_code == 200, r.text[:300]


def test_security_event_identity_from_auth_only(released):
    _, c = released
    inv = c.h["investigator"]
    ev = {"event_id": "SE-1", "category": "watermark_evidence_received", "source_event_id": "W-1",
          "observed_at": "2027-03-01T10:00:00Z"}
    r = c.post(f"/api/v1/exams/{EXAM}/security-events", json=ev, headers=inv)
    assert r.status_code == 200, r.text[:300]
    j = r.json()
    assert j["persisted"] and j["executed"] is False and j["provenance"] == "verified_internal"
    for forged in ({"provenance": "verified_internal"}, {"source_component": "admin"}, {"exam_id": "EX-OTHER1"},
                   {"authenticated": True}):
        assert c.post(f"/api/v1/exams/{EXAM}/security-events", json={**ev, **forged}, headers=inv).status_code == 422
    # category outside the investigator's least-privilege set
    r = c.post(f"/api/v1/exams/{EXAM}/security-events", json={**ev, "event_id": "SE-2", "category": "release_confirmed"},
               headers=inv)
    assert r.status_code == 403


def test_fail_closed_when_service_missing_or_unavailable(released):
    _, c = released
    st = c.app.state
    saved = (st.ghostbrain, st.ghostbrain_status)
    try:
        st.ghostbrain, st.ghostbrain_status = None, "not_integrated"
        r = c.get(f"/api/v1/exams/{EXAM}/incidents", headers=c.h["investigator"])
        assert r.status_code == 501 and r.json()["code"] == "ghostbrain_not_integrated"
        st.ghostbrain_status = "unavailable: dependency missing"
        r = c.get(f"/api/v1/exams/{EXAM}/incidents", headers=c.h["investigator"])
        assert r.status_code == 503 and r.json()["code"] == "ghostbrain_unavailable"
    finally:
        st.ghostbrain, st.ghostbrain_status = saved


def test_loader_refuses_non_production_service(monkeypatch, released):
    from backend.forensics import ghostbrain_api, integration
    env, c = released
    monkeypatch.setattr(integration, "load_ghostbrain", lambda ctx: object())
    svc, status = ghostbrain_api.load_production_ghostbrain(c.app.state.forensics)
    assert svc is None and "refusing non-production" in status

    def boom(ctx):
        raise RuntimeError("dependency down")
    monkeypatch.setattr(integration, "load_ghostbrain", boom)
    svc, status = ghostbrain_api.load_production_ghostbrain(c.app.state.forensics)
    assert svc is None and status.startswith("unavailable")
