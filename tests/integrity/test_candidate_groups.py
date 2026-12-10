"""D036: generator-supplied candidate groups are preserved as units; centre assignment and
A/B/C labels remain random. Synthetic papers only — says nothing about M2's R03-R09."""

import random
import sqlite3
from types import SimpleNamespace

import pytest

from backend.core.system import Invalid
from backend.integrity import selection as sel
from backend.integrity.paper_gate import synthetic_fairness_report
from backend.integrity.synthetic import synthetic_papers
from tests.harness import EXAM, T, bank, build


def _ingest(env, groups=None):
    s = env.system
    s.create_exam(EXAM, T, synthetic=True)
    n = 3 * len(s.centres())
    papers = synthetic_papers(bank(), EXAM, count=n)
    report = synthetic_fairness_report(papers, bank(), EXAM, "2027-02-01T00:00:00Z")
    if groups == "auto":
        ids = [p.paper_id for p in papers]
        random.Random(5).shuffle(ids)
        groups = [ids[i:i + 3] for i in range(0, n, 3)]
    stats = s.ingest(EXAM, bank(), papers, report, expected_papers=n, candidate_groups=groups)
    return papers, groups, stats


def _allocated(env):
    rows = env.system.conn.execute("SELECT centre_id, paper_a, paper_b, paper_c FROM allocations WHERE exam_id=? "
                                   "ORDER BY centre_id", (EXAM,)).fetchall()
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def test_groups_preserved_as_units(tmp_path):
    env = build(tmp_path, 6, 2)
    papers, groups, stats = _ingest(env, "auto")
    assert stats["candidate_groups"]["groups"] == 6
    res = env.system.allocate(EXAM)
    assert res["mode"] == "precomputed_groups"
    alloc = _allocated(env)
    assert {frozenset(t) for t in alloc.values()} == {frozenset(g) for g in groups} and len(alloc) == 6
    by = {p.paper_id: p for p in papers}
    expect = sel.overlap_stats([[by[x] for x in g] for g in groups])
    assert res["intra_centre_overlap"] == expect == {k: v for k, v in stats["candidate_groups"].items() if k != "groups"}


def test_centre_assignment_and_labels_randomised(tmp_path):
    seen_assign, seen_order = set(), set()
    for k in range(4):
        env = build(tmp_path / str(k), 6, 2)
        _, groups, _ = _ingest(env, "auto")
        env.system.allocate(EXAM)
        alloc = _allocated(env)
        seen_assign.add(tuple(frozenset(alloc[c]) for c in sorted(alloc)))
        seen_order.add(tuple(alloc[c] for c in sorted(alloc)))
    assert len(seen_assign) > 1 and len(seen_order) > 1  # identical draws: probability ~1e-8


def test_selected_paper_comes_from_its_group_through_full_flow(tmp_path):
    env = build(tmp_path, 6, 2)
    _, groups, _ = _ingest(env, "auto")
    s = env.system
    s.allocate(EXAM)
    s.submit_selection(EXAM, "C001", "C", env.sign_selection("C001", "C"))
    s.finalize_selection(EXAM)
    s.freeze(EXAM)
    alloc = _allocated(env)
    for cid, ca in s._assignments(EXAM).items():
        assert ca.selected_paper_id in alloc[cid]
        assert any(set(ca.candidate_paper_ids) == set(g) for g in groups)
    assert s.verify_assignments(EXAM)["ok"]


@pytest.mark.parametrize("mutate, msg", [
    (lambda g: [g[0][:2]] + g[1:], "exactly 3 distinct"),
    (lambda g: [[g[0][0], g[0][0], g[0][1]]] + g[1:], "exactly 3 distinct"),
    (lambda g: [[g[1][0], g[0][1], g[0][2]]] + g[1:], "more than one group"),
    (lambda g: [["P9999", g[0][1], g[0][2]]] + g[1:], "unknown paper"),
    (lambda g: g[:-1], "not in any group"),
    (lambda g: [], "non-empty"),
])
def test_invalid_groups_rejected_at_ingest(tmp_path, mutate, msg):
    env = build(tmp_path, 6, 2)
    s = env.system
    s.create_exam(EXAM, T, synthetic=True)
    papers = synthetic_papers(bank(), EXAM, count=18)
    report = synthetic_fairness_report(papers, bank(), EXAM, "2027-02-01T00:00:00Z")
    ids = [p.paper_id for p in papers]
    good = [ids[i:i + 3] for i in range(0, 18, 3)]
    with pytest.raises(Invalid) as e:
        s.ingest(EXAM, bank(), papers, report, expected_papers=18, candidate_groups=mutate(good))
    assert e.value.code == "invalid_candidate_groups" and msg in str(e.value)
    assert s.state(EXAM).value == "DRAFT"  # nothing persisted
    assert s.conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 0


def test_groups_immutable_and_default_allocation_unchanged(tmp_path):
    env = build(tmp_path / "g", 6, 2)
    _ingest(env, "auto")
    with pytest.raises(sqlite3.DatabaseError):
        env.system.conn.execute("UPDATE candidate_groups SET group_index = 0")
    with pytest.raises(sqlite3.DatabaseError):
        env.system.conn.execute("DELETE FROM candidate_groups")
    env2 = build(tmp_path / "r", 6, 2)
    _ingest(env2, None)
    res = env2.system.allocate(EXAM)
    assert res["mode"] == "random" and res["intra_centre_overlap"]["pairs"] == 18


def test_overlap_stats():
    P = lambda *q: SimpleNamespace(question_ids=list(q))  # noqa: E731
    st = sel.overlap_stats([[P(1, 2, 3), P(4, 5, 6), P(7, 8, 9)], [P(1, 2, 3), P(1, 2, 9), P(3, 9, 10)]])
    assert st == {"pairs": 6, "max_overlap": 2, "mean_overlap": round((0 + 0 + 0 + 2 + 1 + 1) / 6, 4),
                  "zero_overlap_pairs": 3}


@pytest.mark.slow
def test_live_http_ingestion_full_size_with_groups(tmp_path):
    """Full-size payload over HTTP: 500 centres, 3,000 questions, 1,500 papers, 500 groups."""
    import json
    from fastapi.testclient import TestClient
    from offline_client.edge import create_credential
    from tests.forensics.helpers import central_api
    env = build(tmp_path, 0, 0)
    for i in range(1, 501):
        env.system.register_centre(create_credential(f"C{i:03d}", tmp_path / "c" / f"C{i:03d}.json", offline=i > 400))
    papers = synthetic_papers(bank(), EXAM, count=1500)
    report = synthetic_fairness_report(papers, bank(), EXAM, "2027-02-01T00:00:00Z")
    ids = [p.paper_id for p in papers]
    groups = [ids[i:i + 3] for i in range(0, 1500, 3)]
    payload = json.dumps({"bank": [q.model_dump(mode="json") for q in bank()],
                          "papers": [p.model_dump(mode="json") for p in papers],
                          "fairness_report": report.model_dump(mode="json"), "candidate_groups": groups})
    app = central_api(env)
    with TestClient(app) as c:
        h = {"Authorization": f"Bearer {app.state.tokens['admin']}", "Content-Type": "application/json"}
        assert c.post("/api/v1/exams", json={"exam_id": EXAM, "release_at": T}, headers=h).status_code == 200
        r = c.post(f"/api/v1/exams/{EXAM}/papers:ingest", content=payload, headers=h)
        assert r.status_code == 200, r.text[:500]
        assert r.json()["papers"] == 1500 and r.json()["candidate_groups"]["groups"] == 500
        a = c.post(f"/api/v1/exams/{EXAM}/allocation", headers=h).json()
        assert a["mode"] == "precomputed_groups" and a["centres"] == 500
    assert len(payload) > 1_000_000
