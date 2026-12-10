"""Isolated SQLite integration through M1's real GhostPaperSystem (tests/harness.py), temp DB only.

Ingestion goes through GhostPaperSystem.ingest (M1 gate + inserts + audit) — never direct SQL writes.
Then M1's real allocate() + finalize_selection() run, and we measure ACTUAL within-centre overlap
and validate the ACTUAL 500 selected papers (test-exam data, not production).
"""

import json
from pathlib import Path

import pytest

from backend.paper_engine.analytics import validate_selection
from backend.paper_engine.integration import allocation_overlap, ingest, m1_status
from backend.schemas.models import FairnessReport, Paper, Question

pytestmark = pytest.mark.skipif(not m1_status()["backend.core.system.GhostPaperSystem"],
                                reason="PENDING: M1 GhostPaperSystem not in checkout")
ROOT = Path(__file__).resolve().parents[2]
PROD_DB = ROOT / "data" / "ghost_paper.sqlite3"


def _assert_groups_preserved(allocs: dict, groups: list, papers) -> dict:
    """Every M1 centre triple must be exactly one GhostForge group; within-centre overlap must be 0."""
    assert len(allocs) == 500
    assert {frozenset(v) for v in allocs.values()} == {frozenset(g) for g in groups}
    actual = allocation_overlap(allocs, papers)
    assert actual["within_centre"]["max"] == 0 and actual["within_centre"]["pairs"] == 1500
    return actual


def test_isolated_sqlite_ingest_allocate_select(tmp_path, bank, full):
    from backend.core.database import connect
    from tests.harness import T, build

    prod_before = PROD_DB.stat().st_mtime if PROD_DB.exists() else None
    gen, papers, report = full
    exam = papers[0].exam_id
    env = build(tmp_path, n_centres=500, n_offline=100)
    s = env.system
    s.create_exam(exam, T)
    assert s.state(exam).name == "DRAFT"

    stats = ingest(s, exam, bank, papers, report, candidate_groups=gen.last_groups)
    assert stats["candidate_groups"]["groups"] == 500 and stats["candidate_groups"]["max_overlap"] == 0
    assert stats["papers"] == 1500 and all(v <= 0.5 for v in stats["rasch_spread"].values())
    assert s.state(exam).name == "GENERATED"

    # M1's real allocation + blind selection (all centres resolved by M1's committed fallback seed).
    alloc = s.allocate(exam)
    assert alloc["mode"] == "precomputed_groups" and alloc["intra_centre_overlap"]["max_overlap"] == 0
    allocs = {r[0]: [r[1], r[2], r[3]] for r in s.conn.execute(
        "SELECT centre_id, paper_a, paper_b, paper_c FROM allocations WHERE exam_id=?", (exam,))}
    actual = _assert_groups_preserved(allocs, gen.last_groups, papers)
    s.finalize_selection(exam)
    assignments = list(s._assignments(exam).values())
    sel = validate_selection(assignments, papers, bank)
    assert sel["passed"], sel["errors"]
    assert sel["selected_count"] == 500 and all(v <= 0.5 for v in sel["spreads"].values())

    db = tmp_path / "data" / "central.sqlite3"
    s.conn.close()
    conn = connect(db)  # reopen: persistence check
    q = lambda sql: conn.execute(sql, (exam,)).fetchone()[0]  # noqa: E731
    assert q("SELECT COUNT(*) FROM questions WHERE exam_id=?") == 3000
    assert q("SELECT COUNT(*) FROM papers WHERE exam_id=?") == 1500
    assert q("SELECT COUNT(*) FROM fairness_reports WHERE exam_id=?") == 1
    assert q("SELECT COUNT(*) FROM assignments WHERE exam_id=?") == 500
    assert Question.model_validate_json(q("SELECT json FROM questions WHERE exam_id=? ORDER BY question_id LIMIT 1")) == bank[0]
    assert Paper.model_validate_json(q("SELECT json FROM papers WHERE exam_id=? ORDER BY paper_id LIMIT 1")) == papers[0]
    assert FairnessReport.model_validate_json(q("SELECT json FROM fairness_reports WHERE exam_id=?")).passed
    print("\nM2_SQLITE_INTEGRATION " + json.dumps({
        "ingest_stats": stats, "actual_within_centre": actual["within_centre"],
        "actual_cross_centre": actual["cross_centre"], "selection_spreads": sel["spreads"],
        "selection_overlap": sel["overlap"]}, default=str))
    conn.close()
    assert (PROD_DB.stat().st_mtime if PROD_DB.exists() else None) == prod_before  # production DB untouched


def test_live_http_ingestion_of_ghostforge_payload(tmp_path, bank, full):
    """Real GhostForge payload over M1's authenticated HTTP API (TestClient, temp DB)."""
    from fastapi.testclient import TestClient
    from offline_client.edge import create_credential
    from tests.forensics.helpers import central_api
    from tests.harness import T, build

    from backend.paper_engine.integration import ingest_request

    gen, papers, report = full
    exam = papers[0].exam_id
    env = build(tmp_path, 0, 0)
    for i in range(1, 501):
        env.system.register_centre(create_credential(f"C{i:03d}", tmp_path / "c" / f"C{i:03d}.json", offline=i > 400))
    payload = json.dumps(ingest_request(exam, bank, papers, report, gen.last_groups))
    app = central_api(env)
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {app.state.tokens['admin']}", "Content-Type": "application/json"}
        assert c.post("/api/v1/exams", json={"exam_id": exam, "release_at": T}, headers=h).status_code == 200
        assert c.post(f"/api/v1/exams/{exam}/papers:ingest", content=payload).status_code in (401, 403)  # no token
        r = c.post(f"/api/v1/exams/{exam}/papers:ingest", content=payload, headers=h)
        assert r.status_code == 200, r.text[:500]
        body = r.json()
        assert body["papers"] == 1500 and body["candidate_groups"]["groups"] == 500
        assert all(v <= 0.5 for v in body["rasch_spread"].values())
        a = c.post(f"/api/v1/exams/{exam}/allocation", headers=h).json()
        assert a["mode"] == "precomputed_groups" and a["centres"] == 500
        assert a["intra_centre_overlap"]["max_overlap"] == 0
    conn = env.system.conn
    allocs = {r[0]: [r[1], r[2], r[3]] for r in conn.execute(
        "SELECT centre_id, paper_a, paper_b, paper_c FROM allocations WHERE exam_id=?", (exam,))}
    actual = _assert_groups_preserved(allocs, gen.last_groups, papers)
    print("\nM2_HTTP_INTEGRATION " + json.dumps({"ingest": body, "allocation": a,
                                                   "within_centre": actual["within_centre"]}, default=str))
