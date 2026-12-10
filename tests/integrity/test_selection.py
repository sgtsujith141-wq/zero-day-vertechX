"""R10 (structure, small scale; full 500/1500 scale in tests/integration/test_simulation.py)."""

import sqlite3

import pytest

from backend.core.system import Conflict, Forbidden, Invalid
from backend.integrity import selection as sel
from backend.integrity.paper_gate import synthetic_fairness_report
from backend.integrity.synthetic import synthetic_papers
from backend.schemas.models import Paper
from tests.harness import EXAM, T, bank, build, to_state


@pytest.fixture
def env(tmp_path):
    return build(tmp_path, n_centres=6, n_offline=2)


def test_allocation_three_unique_candidates_per_centre_and_commitment(env):
    to_state(env, "GENERATED")
    rows = env.system.conn.execute("SELECT centre_id, paper_a, paper_b, paper_c, salt_hex, label_commitment "
                                   "FROM allocations WHERE exam_id=?", (EXAM,)).fetchall()
    assert len(rows) == 6
    papers = [p for r in rows for p in r[1:4]]
    assert len(papers) == 18 == len(set(papers))
    labels = {}
    for cid, a, b, c, salt, lc in rows:
        assert sel.label_commitment(EXAM, cid, bytes.fromhex(salt), (a, b, c)) == lc
        labels[cid] = lc
    meta = env.system.conn.execute("SELECT allocation_commitment, fallback_commitment FROM allocation_meta").fetchone()
    assert sel.allocation_commitment(EXAM, labels, meta[1]) == meta[0]
    assert env.system.allocate(EXAM)["already_allocated"] is True  # idempotent, not re-drawn


def test_duplicate_allocation_rejected_by_store(env):
    to_state(env, "GENERATED")
    taken = env.system.conn.execute("SELECT paper_b FROM allocations WHERE centre_id='C001'").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError):  # same paper in a different slot for another centre
        env.system.conn.execute("INSERT INTO allocation_papers VALUES (?,?,?,?)", (EXAM, taken, "C002", "A"))
    with pytest.raises(sqlite3.IntegrityError):  # second allocation row for a centre
        env.system.conn.execute("INSERT INTO allocations VALUES (?,?,?,?,?,?,?)",
                                (EXAM, "C001", "P0901", "P0902", "P0903", "00", "00"))
    assert env.system.conn.execute("SELECT COUNT(*) FROM allocation_papers").fetchone()[0] == 18
    with pytest.raises(sqlite3.DatabaseError):
        env.system.conn.execute("UPDATE allocations SET paper_a='P0002'")


def test_superintendent_view_is_blind(env):
    to_state(env, "GENERATED")
    view = env.system.selection_options(EXAM, "C001")
    assert view["options"] == ["A", "B", "C"]
    text = str(view)
    assert "P0" not in text and "stem" not in text and "difficulty" not in text


def test_selection_authorization_finality_and_idempotency(env):
    to_state(env, "GENERATED")
    s = env.system
    with pytest.raises(Forbidden):  # signed with another centre's key
        s.submit_selection(EXAM, "C001", "A", env.sign_selection("C002", "A"))
    with pytest.raises(Forbidden):  # signature over a different label
        s.submit_selection(EXAM, "C001", "A", env.sign_selection("C001", "B"))
    assert s.submit_selection(EXAM, "C001", "A", env.sign_selection("C001", "A"))["status"] == "confirmed"
    assert s.submit_selection(EXAM, "C001", "A", env.sign_selection("C001", "A"))["status"] == "already_confirmed"
    with pytest.raises(Conflict):
        s.submit_selection(EXAM, "C001", "C", env.sign_selection("C001", "C"))
    with pytest.raises(sqlite3.DatabaseError):
        s.conn.execute("UPDATE selections SET label='C'")
    kinds = [r[0] for r in s.conn.execute("SELECT kind FROM selection_attempts WHERE centre_id='C001'")]
    assert "unauthorized" in kinds and "change_rejected" in kinds


def test_fallback_is_precommitted_and_verifiable(env):
    to_state(env, "SELECTED", superintendents=2)
    s = env.system
    seed_hex, fb_commit = s.conn.execute("SELECT fallback_seed_hex, fallback_commitment FROM allocation_meta").fetchone()
    assert sel.fallback_commitment(EXAM, bytes.fromhex(seed_hex)) == fb_commit
    for cid, label, method in s.conn.execute("SELECT centre_id, label, method FROM selections"):
        if method == "fallback":
            assert label == sel.fallback_label(bytes.fromhex(seed_hex), EXAM, cid)
    methods = [r[0] for r in s.conn.execute("SELECT method FROM selections")]
    assert methods.count("superintendent") == 2 and methods.count("fallback") == 4


def test_selection_frozen_after_finalize(env):
    to_state(env, "SELECTED")
    with pytest.raises(Conflict):
        env.system.submit_selection(EXAM, "C006", "A", "A" * 88)


def test_selected_paper_matches_label_and_unselected_never_packaged(env):
    to_state(env, "DISTRIBUTED")
    s = env.system
    for cid, ca in s._assignments(EXAM).items():
        a, b, c = s.conn.execute("SELECT paper_a, paper_b, paper_c FROM allocations WHERE centre_id=?", (cid,)).fetchone()
        label = s.conn.execute("SELECT label FROM selections WHERE centre_id=?", (cid,)).fetchone()[0]
        assert ca.selected_paper_id == {"A": a, "B": b, "C": c}[label]
        assert ca.frozen
    packaged = {r[0] for r in s.conn.execute("SELECT json_extract(json, '$.context.paper_id') FROM packages")}
    selected = {ca.selected_paper_id for ca in s._assignments(EXAM).values()}
    assert packaged == selected and len(packaged) == 6
    fv = s.forensic_view(EXAM)
    assert sum(p["status"] == "unselected" for p in fv["papers"]) == 12
    # bundles reveal only the selected paper's context
    import json
    for cid in env.creds:
        b = json.loads(env.bundle_path(cid).read_text())
        others = set(s._assignments(EXAM)[cid].candidate_paper_ids) - {s._assignments(EXAM)[cid].selected_paper_id}
        assert not any(o in json.dumps(b) for o in others)


def test_lifecycle_rejects_invalid_transitions(env):
    s = env.system
    s.create_exam(EXAM, T, synthetic=True)
    with pytest.raises(Conflict):
        s.freeze(EXAM)
    with pytest.raises(Conflict):
        s.finalize_selection(EXAM)
    with pytest.raises(Conflict):
        s.issue_offline_token(EXAM, "C001")
    with pytest.raises(Conflict):  # release time is immutable
        s.create_exam(EXAM, "2027-03-02T09:00:00Z")


def test_gate_refuses_invalid_papers(env):
    s = env.system
    s.create_exam(EXAM, T, synthetic=True)
    papers = synthetic_papers(bank(), EXAM, count=18)
    report = synthetic_fairness_report(papers, bank(), EXAM, "2027-02-01T00:00:00Z")
    bad = papers[0].model_dump(mode="json")
    bad["question_ids"][0] = papers[1].question_ids[0] if papers[1].question_ids[0] not in bad["question_ids"] else bad["question_ids"][0]
    bad["paper_sha256"] = "0" * 64
    broken = [Paper.model_validate(bad)] + papers[1:]
    with pytest.raises(Invalid, match="paper_sha256"):
        s.ingest(EXAM, bank(), broken, report, expected_papers=18)
    failing = report.model_copy(update={"passed": False, "all_constraints_satisfied": False})
    with pytest.raises(Invalid, match="fairness report"):
        s.ingest(EXAM, bank(), papers, failing, expected_papers=18)
    with pytest.raises(Invalid, match="expected 18"):
        s.ingest(EXAM, bank(), papers[:17], report, expected_papers=18)
    assert s.state(EXAM).value == "DRAFT"
