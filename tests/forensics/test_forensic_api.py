"""HTTP: investigator authorization, exam scope, pre-release restriction, evidence upload, pending routes."""

import io

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.core.config import Settings
from backend.schemas.models import LeakReport
from tests.forensics.test_pdf_intake import LINES, text_pdf
from tests.harness import EXAM, build, to_state


def _client(env, **settings):
    from backend.api.main import create_app
    from time_service.client import TimeServiceClient
    app = create_app(time_client=TimeServiceClient(env.ts_app.state.identity_public, client=TestClient(env.ts_app)),
                     settings=Settings(data_dir=env.tmp / "data", database_path=env.tmp / "data" / "central.sqlite3",
                                       **settings))
    c = TestClient(app)
    c.__enter__()
    tok = app.state.tokens
    c.h = {r: {"Authorization": f"Bearer {tok[r]}"} for r in tok}
    return c


@pytest.fixture
def pre(tmp_path):
    return to_state(build(tmp_path, 6, 2), "RELEASE_READY")


@pytest.fixture
def post(tmp_path):
    e = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    e.after_T()
    e.system.release_online(EXAM, "C001")
    return e


def test_roles_on_forensic_reads(post):
    c = _client(post)
    for path in ("forensics/release-evidence", "forensics/audit-snapshot", "forensics/checkpoints", "evidence"):
        url = f"/api/v1/exams/{EXAM}/{path}"
        assert c.get(url).status_code == 401
        assert c.get(url, headers=c.h["operator"]).status_code == 403
        assert c.get(url, headers=c.h["investigator"]).status_code == 200, path
    rel = c.get(f"/api/v1/exams/{EXAM}/forensics/release-evidence", headers=c.h["investigator"]).json()
    assert rel["counts"]["token_issued"] == 1 and rel["counts"]["decryption_confirmed"] == 0
    assert c.get("/api/v1/exams/EX-NONE/forensics/release-evidence", headers=c.h["investigator"]).status_code == 404
    snap = c.get(f"/api/v1/exams/{EXAM}/forensics/audit-snapshot?actions=release_online", headers=c.h["investigator"]).json()
    assert [e["event"]["action"] for e in snap["events"]] == ["release_online"]
    assert snap["events"][0]["status"] == "verified"


def test_pre_release_question_content_restricted_and_grants(pre):
    c = _client(pre)
    h = c.h["investigator"]
    for path in ("bank", "papers", "assignments"):
        r = c.get(f"/api/v1/exams/{EXAM}/forensics/{path}", headers=h)
        assert r.status_code == 403 and r.json()["code"] == "pre_release_restricted", path
    body = {"incident_id": "INC-early01", "reason": "credible pre-release leak report received", "minutes": 30}
    assert c.post(f"/api/v1/exams/{EXAM}/forensics/early-access", json=body, headers=h).status_code == 403
    g = c.post(f"/api/v1/exams/{EXAM}/forensics/early-access", json=body, headers=c.h["admin"]).json()
    ok = c.get(f"/api/v1/exams/{EXAM}/forensics/bank", headers=h | {"X-Forensic-Grant": g["grant_id"]})
    assert ok.status_code == 200 and ok.json()["access_basis"] == f"early_access:{g['grant_id']}"
    assert c.get(f"/api/v1/exams/{EXAM}/forensics/bank",
                 headers=h | {"X-Forensic-Grant": "GRT-forged"}).status_code == 403
    actions = [e.details.get("access_op") for e in pre.system.audit.events("central-authority")]
    assert {"early_access_granted", "early_access_used", "pre_release_access_denied"} <= set(actions)


def test_expired_grant_denied(pre):
    from backend.forensics.integration import ForensicAccessDenied, build_forensic_context
    from backend.forensics.vault import Actor
    ctx = build_forensic_context(pre.system)
    g = ctx.grant_early_access(EXAM, incident_id="INC-early02", reason="credible leak tip received", minutes=1,
                               actor=Actor("admin", "a"))
    import backend.forensics.integration as integ
    real = integ.datetime

    class Later(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) + integ.timedelta(minutes=5)
    integ.datetime = Later
    try:
        with pytest.raises(ForensicAccessDenied):
            ctx.forensic_inputs(EXAM, Actor("investigator", "i"), grant_id=g["grant_id"])
    finally:
        integ.datetime = real


def test_evidence_upload_pdf_extraction_and_content_access(post):
    c = _client(post)
    h = c.h["investigator"]
    pdf = text_pdf(LINES)
    r = c.post(f"/api/v1/exams/{EXAM}/evidence?incident_id=INC-leak0001", content=pdf,
               headers=h | {"X-Original-Name": "telegram_leak.pdf", "X-Declared-Media-Type": "application/pdf"})
    assert r.status_code == 200, r.text
    out = r.json()
    ev, ex = out["evidence"], out["extraction"]
    assert ev["media_type"] == "application/pdf" and ev["incident_ids"] == ["INC-leak0001"]
    assert ex["status"] == "ok" and ex["text_evidence_id"] and ex["input_sha256"] == ev["sha256"]
    assert "text" not in ex  # extracted text lives in the vault as derived evidence, not in the response
    url = f"/api/v1/exams/{EXAM}/evidence/{ev['evidence_id']}"
    assert c.get(url + "/content", headers=h).status_code == 422  # purpose required (query)
    assert c.get(url + "/content?purpose=attribution", headers=c.h["admin"]).status_code == 403
    got = c.get(url + "/content?purpose=attribution", headers=h)
    assert got.status_code == 200 and got.content == pdf and got.headers["cache-control"] == "no-store"
    text = c.get(f"/api/v1/exams/{EXAM}/evidence/{ex['text_evidence_id']}/content?purpose=review", headers=h)
    assert b"constant acceleration" in text.content
    assert c.post(url + ":verify", headers=c.h["admin"]).json()["integrity_status"] == "intact"
    assert c.get(f"/api/v1/exams/EX-OTHER/evidence/{ev['evidence_id']}", headers=h).status_code == 404
    custody = c.get(url + "/custody", headers=h).json()["custody"]
    assert [x["operation"] for x in custody][:3] == ["store", "link_incident", "retrieve"]


def test_evidence_upload_limits(post):
    c = _client(post, evidence_max_upload_bytes=2048)
    h = c.h["investigator"]
    big = c.post(f"/api/v1/exams/{EXAM}/evidence", content=b"%PDF-1.7\n" + b"0" * 4096, headers=h)
    assert big.status_code == 413 and big.json()["code"] == "evidence_too_large"
    bad = c.post(f"/api/v1/exams/{EXAM}/evidence", content=b"%PDF-1.4\ngarbage", headers=h).json()
    assert bad["extraction"]["status"] == "rejected" and bad["evidence"]["sha256"]  # original preserved
    w = PdfWriter()
    w.add_blank_page(100, 100)
    b = io.BytesIO()
    w.write(b)
    scan = c.post(f"/api/v1/exams/{EXAM}/evidence", content=b.getvalue(), headers=h).json()
    assert scan["extraction"]["status"] == "ocr_required" and "text_evidence_id" not in scan["extraction"]
    trav = c.post(f"/api/v1/exams/{EXAM}/evidence", content=b"x", headers=h | {"X-Original-Name": "../../etc/passwd"})
    assert trav.status_code == 422
    assert c.post(f"/api/v1/exams/{EXAM}/evidence", content=b"x", headers=c.h["operator"]).status_code == 403


def test_leaks_endpoint_pending_without_ghosttrace(post, monkeypatch):
    import backend.api.main as api_main
    monkeypatch.setattr(api_main, "load_investigator", lambda: None)  # factory genuinely unavailable
    c = _client(post)
    leak = {"leak_id": "L1", "exam_id": EXAM, "received_at": "2027-03-01T10:00:00Z", "items": ["q"] * 20}
    assert c.post(f"/api/v1/exams/{EXAM}/leaks", json=leak).status_code == 401
    assert c.post(f"/api/v1/exams/{EXAM}/leaks", json=leak, headers=c.h["admin"]).status_code == 403
    r = c.post(f"/api/v1/exams/{EXAM}/leaks", json=leak, headers=c.h["investigator"])
    assert r.status_code == 501 and r.json()["code"] == "ghosttrace_not_integrated"


def test_leaks_endpoint_uses_adapter_when_investigator_present(post):
    """Test double only — exercises M1 wiring, says nothing about GhostTrace / R19-R24."""
    c = _client(post)

    class StubInvestigator:
        def investigate(self, leak, bank, papers, assignments):
            assert len(bank) == 3000 and len(papers) == 18 and len(assignments) == 6
            return LeakReport(report_id="R1", leak_id=leak.leak_id, exam_id=leak.exam_id,
                              generated_at="2027-03-01T10:00:00Z", num_items=20,
                              item_matches=[{"item_index": i, "match_type": "unmatched", "similarity": 0.0}
                                            for i in range(20)],
                              estimated_decoy_fraction=1.0, source_class="inconclusive", paper_attributions=[],
                              overall_confidence=0.0, method="stub", evidence_sha256="0" * 64,
                              score_kind="heuristic_score")
    c.app.state.investigator = StubInvestigator()
    leak = {"leak_id": "L1", "exam_id": EXAM, "received_at": "2027-03-01T10:00:00Z", "items": ["q"] * 20}
    r = c.post(f"/api/v1/exams/{EXAM}/leaks", json=leak, headers=c.h["investigator"])
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["adapter_mode"] == "investigate" and j["report"]["source_class"] == "inconclusive"
    assert j["submission_evidence_id"].startswith("EVD-") and j["evidence_context"]["access_basis"] == "post_release"
    wrong = dict(leak, exam_id="EX-OTHER1")
    assert c.post(f"/api/v1/exams/{EXAM}/leaks", json=wrong, headers=c.h["investigator"]).status_code == 422


def test_ghostbrain_routes_require_auth_and_are_live_only_when_integrated(post):
    c = _client(post)
    for method, path in (("post", "incidents"), ("get", "incidents"), ("get", "incidents/INC-0001"),
                         ("post", "incidents/INC-0001/correlate"), ("get", "incidents/INC-0001/timeline"),
                         ("get", "incidents/INC-0001/recommendations"), ("post", "incidents/INC-0001/reviews")):
        url = f"/api/v1/exams/{EXAM}/{path}"
        assert getattr(c, method)(url).status_code == 401
    r = c.get(f"/api/v1/exams/{EXAM}/incidents", headers=c.h["investigator"])
    if c.app.state.ghostbrain is None:   # M3 absent: still 501, never a fabricated result
        assert r.status_code == 501 and r.json()["code"] == "ghostbrain_not_integrated"
    else:                                # real production service: integrated (tests/forensics/test_ghostbrain_api.py)
        assert r.status_code == 200 and r.json()["incidents"] == []


def test_forensic_papers_separates_issuance_from_confirmation(post):
    c = _client(post)
    view = c.get(f"/api/v1/exams/{EXAM}/forensics/papers", headers=c.h["investigator"]).json()
    rel = [p for p in view["papers"] if p["status"] == "released"]
    assert len(rel) == 1 and rel[0]["token_issued"] and rel[0]["decryption_confirmation"] == "unconfirmed"
    assert view["access_basis"] == "post_release" and "status_note" in view


def test_leaks_endpoint_with_real_ghosttrace_when_merged(post):
    """End-to-end with M3's REAL investigator over HTTP. SKIPPED when M3 is not merged."""
    import importlib
    if not hasattr(importlib.import_module("backend.leak_intelligence"), "make_investigator"):
        pytest.skip("M3 GhostTrace not merged in this checkout")
    c = _client(post)
    assert c.app.state.investigator is not None
    s = post.system
    paper = s._papers(EXAM)[s._assignments(EXAM)["C001"].selected_paper_id]
    bank = s._bank(EXAM)
    items = [bank[q].content.stem for q in paper.question_ids[:25]]
    leak = {"leak_id": "L-REAL", "exam_id": EXAM, "received_at": "2027-03-01T10:00:00Z", "items": items}
    r = c.post(f"/api/v1/exams/{EXAM}/leaks", json=leak, headers=c.h["investigator"])
    assert r.status_code == 200, r.text[:500]
    report = LeakReport.model_validate(r.json()["report"])
    assert report.leak_id == "L-REAL" and report.num_items == 25
    j = r.json()
    assert j["adapter_mode"] == "investigate_forensic_details"
    assert j["evidence_bundle_id"] and "detailed_matches" not in r.text  # bundle vaulted, not returned
    assert report.score_kind.value == "heuristic_score" and report.paper_attributions  # schema v1.2.0 (D046)
    assert all(a.heuristic_score.calibration_status == "uncalibrated" and a.calibrated_posterior is None
               for a in [*report.paper_attributions, *report.setter_attributions])
    assert '"posterior"' not in r.text and "credible_interval" not in r.text
    m = c.get(f"/api/v1/exams/{EXAM}/evidence/{j['evidence_bundle_id']}", headers=c.h["investigator"])
    assert m.status_code == 200 and items[0] not in m.text  # metadata only, no content
    # bundle preserved + encrypted: only the investigator may read content, with a stated purpose
    bid = j["evidence_bundle_id"]
    url = f"/api/v1/exams/{EXAM}/evidence/{bid}/content?purpose=bundle-review"
    for other in ("admin", "operator", "auditor"):
        if other in c.h:
            assert c.get(url, headers=c.h[other]).status_code == 403, other
    got = c.get(url, headers=c.h["investigator"])
    assert got.status_code == 200
    import json as _json
    bundle = _json.loads(got.content)
    assert bundle["report_id"] == report.report_id and bundle["exam_id"] == EXAM and bundle["leak_id"] == "L-REAL"
    assert c.get(f"/api/v1/exams/EX-OTHER/evidence/{bid}", headers=c.h["investigator"]).status_code == 404
    blobs = [f for f in (post.system.data_dir / "evidence").rglob("*") if f.is_file()]
    assert blobs and not any(b"detailed_matches" in f.read_bytes() or report.report_id.encode() in f.read_bytes()
                             for f in blobs)  # ciphertext at rest, no plaintext bundle on disk

