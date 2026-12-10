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


def test_isolated_sqlite_ingest_allocate_select(tmp_path, bank, full):
    from backend.core.database import connect
    from tests.harness import T, build

    prod_before = PROD_DB.stat().st_mtime if PROD_DB.exists() else None
    _, papers, report = full
    exam = papers[0].exam_id
    env = build(tmp_path, n_centres=500, n_offline=100)
    s = env.system
    s.create_exam(exam, T)
    assert s.state(exam).name == "DRAFT"

    stats = ingest(s, exam, bank, papers, report)
    assert stats["papers"] == 1500 and all(v <= 0.5 for v in stats["rasch_spread"].values())
    assert s.state(exam).name == "GENERATED"

    # M1's real allocation + blind selection (all centres resolved by M1's committed fallback seed).
    s.allocate(exam)
    allocs = {r[0]: [r[1], r[2], r[3]] for r in s.conn.execute(
        "SELECT centre_id, paper_a, paper_b, paper_c FROM allocations WHERE exam_id=?", (exam,))}
    assert len(allocs) == 500
    actual = allocation_overlap(allocs, papers)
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
