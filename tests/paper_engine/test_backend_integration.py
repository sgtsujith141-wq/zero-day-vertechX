"""GhostForge (M2) -> M1 backend over the authenticated HTTP API (in-process FastAPI TestClient).

Reuses the session-scoped full-scale GhostForge run (`full` fixture: 3,000 questions, 1,500 papers,
500 optimised groups) so no extra generation happens. Isolated temp SQLite; production DB untouched.
Real-network (TCP) HTTP is exercised separately by scripts/http_ingest_ghostforge.py.
"""

import json
import math
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from backend.core.database import connect
from backend.integrity import selection as sel
from backend.security.primitives import b64e, ed25519_sign
from offline_client.server import signed_centre_headers
from tests.forensics.helpers import central_api
from tests.harness import T, build

PROD_DB = None  # resolved lazily from default settings


def _payload(bank, papers, report, groups):
    return {"bank": [q.model_dump(mode="json") for q in bank], "papers": [p.model_dump(mode="json") for p in papers],
            "fairness_report": report.model_dump(mode="json"),
            # GhostForge export shape (reports/candidate_groups.json), unmodified
            "candidate_groups": [{"group_id": f"G{i + 1:03d}", "paper_ids": g} for i, g in enumerate(groups)]}


@pytest.fixture(scope="module")
def gf_env(tmp_path_factory, bank, full):
    from backend.core.config import Settings
    prod = Settings().database_path
    prod_before = prod.stat().st_mtime if prod.exists() else None
    g, papers, report = full
    exam = papers[0].exam_id
    tmp = tmp_path_factory.mktemp("gf_http")
    env = build(tmp, n_centres=500, n_offline=100)
    app = central_api(env)
    with TestClient(app) as c:
        c.h = {r: {"Authorization": f"Bearer {t}"} for r, t in app.state.tokens.items()}
        yield {"c": c, "env": env, "exam": exam, "bank": bank, "papers": papers, "report": report,
               "groups": [list(x) for x in g.last_groups], "db": tmp / "data" / "central.sqlite3"}
    assert (prod.stat().st_mtime if prod.exists() else None) == prod_before  # production DB untouched


def test_http_ingest_rejections_then_success_and_persistence(gf_env):
    c, exam, h = gf_env["c"], gf_env["exam"], gf_env["c"].h
    bank, papers, report, groups = gf_env["bank"], gf_env["papers"], gf_env["report"], gf_env["groups"]
    assert c.post("/api/v1/exams", json={"exam_id": exam, "release_at": T}, headers=h["admin"]).status_code == 200
    url = f"/api/v1/exams/{exam}/papers:ingest"
    good = _payload(bank, papers, report, groups)
    raw = json.dumps(good)

    def nothing_persisted():
        db = connect(gf_env["db"])
        try:
            return all(db.execute(f"SELECT COUNT(*) FROM {t} WHERE exam_id=?", (exam,)).fetchone()[0] == 0
                       for t in ("questions", "papers", "fairness_reports", "candidate_groups"))
        finally:
            db.close()

    ct = {"Content-Type": "application/json"}
    assert c.post(url, content=raw, headers=ct).status_code == 401                       # unauthenticated
    assert c.post(url, content=raw, headers=h["operator"] | ct).status_code == 403        # wrong role
    bad_paper = json.loads(raw)
    bad_paper["papers"][0]["question_ids"] = bad_paper["papers"][0]["question_ids"][:89]  # malformed paper
    assert c.post(url, json=bad_paper, headers=h["admin"]).status_code in (400, 422)
    for mutate in (lambda gs: gs[:-1],                                                     # missing candidates
                   lambda gs: [{**gs[0], "paper_ids": gs[0]["paper_ids"][:2]}] + gs[1:],  # incomplete group
                   lambda gs: [{**gs[0], "paper_ids": [gs[1]["paper_ids"][0]] + gs[0]["paper_ids"][1:]}] + gs[1:],
                   lambda gs: [{**gs[0], "paper_ids": ["P9999"] + gs[0]["paper_ids"][1:]}] + gs[1:]):  # unknown
        body = json.loads(raw)
        body["candidate_groups"] = mutate(body["candidate_groups"])
        r = c.post(url, json=body, headers=h["admin"])
        assert r.status_code in (400, 409, 422) and "candidate" in r.text, r.text[:300]
    assert nothing_persisted()
    assert c.get(f"/api/v1/exams/{exam}", headers=h["admin"]).json()["state"] == "DRAFT"

    r = c.post(url, content=raw, headers=h["admin"] | ct)
    assert r.status_code == 200, r.text[:500]
    st = r.json()
    assert st["papers"] == 1500 and all(v <= 0.5 for v in st["rasch_spread"].values())
    assert st["candidate_groups"] == {"groups": 500, "pairs": 1500, "max_overlap": 0, "mean_overlap": 0.0,
                                      "zero_overlap_pairs": 1500}
    db = connect(gf_env["db"])  # reopen: persisted
    q = lambda sql: db.execute(sql, (exam,)).fetchone()[0]  # noqa: E731
    assert q("SELECT COUNT(*) FROM questions WHERE exam_id=?") == 3000
    assert q("SELECT COUNT(*) FROM papers WHERE exam_id=?") == 1500
    assert q("SELECT COUNT(*) FROM fairness_reports WHERE exam_id=?") == 1
    assert q("SELECT COUNT(*) FROM candidate_groups WHERE exam_id=?") == 1500
    assert q("SELECT state FROM exams WHERE exam_id=?") == "GENERATED"
    db.close()


def test_allocation_blind_selection_freeze_with_ghostforge_papers(gf_env):
    c, exam, h, env = gf_env["c"], gf_env["exam"], gf_env["c"].h, gf_env["env"]
    papers = {p.paper_id: p for p in gf_env["papers"]}
    bank = {q.content.question_id: q for q in gf_env["bank"]}
    groups = [frozenset(g) for g in gf_env["groups"]]
    a = c.post(f"/api/v1/exams/{exam}/allocation", headers=h["admin"]).json()
    assert a["mode"] == "precomputed_groups" and a["centres"] == 500 and a["candidates"] == 1500
    assert a["intra_centre_overlap"]["max_overlap"] == 0 and a["intra_centre_overlap"]["mean_overlap"] == 0.0

    db = connect(gf_env["db"])
    rows = db.execute("SELECT centre_id, paper_a, paper_b, paper_c FROM allocations WHERE exam_id=? ORDER BY centre_id",
                      (exam,)).fetchall()
    db.close()
    trios = {r[0]: list(r[1:]) for r in rows}
    assert len(trios) == 500 and {frozenset(t) for t in trios.values()} == set(groups)   # one intact group/centre
    assert Counter(p for t in trios.values() for p in t) == Counter({p: 1 for p in papers})
    ordered = [gf_env["groups"][i] for i in range(500)]
    assert sum(trios[f"C{i + 1:03d}"] == ordered[i] for i in range(500)) < 10   # centre order + labels randomised
    assert sel.overlap_stats([[papers[x] for x in t] for t in trios.values()])["max_overlap"] == 0

    # blind view: labels + commitment only, no paper ids or content
    for cid in ("C001", "C002", "C003"):
        cred = env.cred(cid)
        v = c.get(f"/api/v1/exams/{exam}/selection/{cid}", headers=signed_centre_headers(cred, "selection_view", exam))
        assert v.status_code == 200
        assert not any(p in v.text for p in trios[cid]) and bank[papers[trios[cid][0]].question_ids[0]].content.stem not in v.text
        sig = b64e(ed25519_sign(cred.ed25519_private, sel.SELECTION_LABEL,
                                sel.selection_message(exam, cid, "B", v.json()["label_commitment"])))
        assert c.post(f"/api/v1/exams/{exam}/selection/{cid}", json={"label": "B", "signature_b64": sig}).status_code == 200
    assert c.post(f"/api/v1/exams/{exam}/selection:finalize", headers=h["admin"]).status_code == 200
    fz = c.post(f"/api/v1/exams/{exam}/assignments:freeze", headers=h["admin"])
    assert fz.status_code == 200, fz.text[:300]
    ver = c.get(f"/api/v1/exams/{exam}/assignments:verify", headers=h["admin"]).json()
    assert ver["ok"] and ver["signature_valid"] and ver["assignments"] == 500

    fa = c.get(f"/api/v1/exams/{exam}/forensics/assignments", headers=h["investigator"])
    assert fa.status_code in (200, 403)  # pre-release restriction (D035) may apply
    db = connect(gf_env["db"])
    sel_rows = db.execute("SELECT json FROM assignments WHERE exam_id=?", (exam,)).fetchall()
    db.close()
    from backend.schemas.models import CentreAssignment
    assigns = [CentreAssignment.model_validate_json(r[0]) for r in sel_rows]
    chosen = [x.selected_paper_id for x in assigns]
    assert len(assigns) == 500 and len(set(chosen)) == 500 and len({x.centre_id for x in assigns}) == 500
    assert all(x.selected_paper_id in trios[x.centre_id] for x in assigns)
    for theta in (-1.0, 0.0, 1.0):  # independent recomputation over the 500 selected papers
        es = [math.fsum(1 / (1 + math.exp(-(theta - bank[q].protected.difficulty))) for q in papers[pid].question_ids)
              for pid in chosen]
        assert max(es) - min(es) <= 0.5


def test_dashboard_analytics_and_compliance_are_live_and_content_free(gf_env):
    c, exam = gf_env["c"], gf_env["exam"]
    r = c.get(f"/api/v1/exams/{exam}/analytics/papers")
    assert r.status_code == 200
    a = r.json()
    assert a["data_source"] == "ingested papers" and a["generator_versions"] == ["ghostforge-1.0.0"]
    assert a["questions"]["total"] == 3000 and len(a["questions"]["topics"]) == 10
    assert a["setters"]["total"] == 40 and set(a["setters"]["per_setter"].values()) == {75}
    assert a["candidate_papers"] == 1500 and a["selected_papers"] == 500
    assert all(v["spread"] <= 0.5 for v in a["rasch_spreads"]["candidates"].values())
    assert all(v["spread"] <= 0.5 for v in a["rasch_spreads"]["selected"].values())
    assert a["centre_overlap"]["mode"] == "precomputed_groups" and a["centre_overlap"]["max_overlap"] == 0
    assert a["exposure"]["candidates"]["question"]["unused"] == 0
    assert a["fairness_report"]["passed"] is True
    assert {k: v["status"] for k, v in a["compliance_R03_R09"].items()} == {f"R0{i}": "pass" for i in range(3, 10)}
    bank = gf_env["bank"]
    text = r.text
    assert "correct_option" not in text and "question_ids" not in text
    assert not any(q.content.stem in text for q in bank[::100])
    assert not any(p.paper_id in text for p in gf_env["papers"][::50])


def test_generate_endpoint_uses_real_factories_and_never_falls_back(tmp_path, monkeypatch, full):
    """papers:generate wiring. The CP-SAT run is reused from the session fixture (no 2nd 100 s generation);
    bank, fairness verifier and the M1 gate run for real. Unavailable GhostForge -> 501, nothing persisted."""
    import sys
    import backend.paper_engine as gf
    g, papers, _ = full
    exam = papers[0].exam_id
    env = build(tmp_path, n_centres=0, n_offline=0)
    app = central_api(env)

    class Reuse:
        exam_id = None
        last_groups = g.last_groups
        last_run = g.last_run

        def generate(self, bank, n, seed):
            assert self.exam_id == exam and n == 1500 and seed == 2026
            return papers

    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {app.state.tokens['admin']}"}
        assert c.post("/api/v1/exams", json={"exam_id": exam, "release_at": T}, headers=h).status_code == 200
        monkeypatch.setitem(sys.modules, "backend.paper_engine", None)
        r = c.post(f"/api/v1/exams/{exam}/papers:generate", json={"seed": 2026}, headers=h)
        assert r.status_code == 501 and r.json()["code"] == "ghostforge_not_integrated"
        assert c.get(f"/api/v1/exams/{exam}", headers=h).json()["state"] == "DRAFT"
        monkeypatch.setitem(sys.modules, "backend.paper_engine", gf)
        monkeypatch.setattr(gf, "make_paper_generator", lambda: Reuse())
        assert c.post(f"/api/v1/exams/{exam}/papers:generate", headers={}).status_code == 401
        r = c.post(f"/api/v1/exams/{exam}/papers:generate", json={"seed": 2026}, headers=h)
        assert r.status_code == 200, r.text[:500]
        j = r.json()
        assert j["papers"] == 1500 and j["candidate_groups_supplied"] and j["candidate_groups"]["max_overlap"] == 0
        assert j["source"].startswith("GhostForge") and j["performance"]["seed"] == 2026
        an = c.get(f"/api/v1/exams/{exam}/analytics/papers").json()
        assert an["generation_performance"]["seed"] == 2026
