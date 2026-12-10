"""R05 (90 unique, 9/topic, 1 mark), R06 (<=6/setter), R07 (distinct papers) + render, fingerprints, groups."""

import json
from collections import Counter
from pathlib import Path

import pytest

from backend.core.interfaces import FairnessVerifier, PaperGenerator
from backend.paper_engine import make_fairness_verifier, make_paper_generator
from backend.paper_engine.analytics import overlap_stats, validate_selection
from backend.paper_engine.fairness import composition_violations
from backend.paper_engine.fingerprints import combination_key, membership_index, paper_sha256
from backend.paper_engine.generator import CpSatPaperGenerator
from backend.paper_engine.integration import M1Unavailable, m1_status, run_m1_gate
from backend.paper_engine.validator import leaked_keys, validate_all
from backend.schemas.models import Paper

ROOT = Path(__file__).resolve().parents[2]


def test_protocol_conformance():
    assert isinstance(make_paper_generator(), PaperGenerator)
    assert isinstance(make_fairness_verifier(), FairnessVerifier)


def test_fingerprint_convention_matches_shared_fixture():
    fx = json.loads((ROOT / "tests/fixtures/paper.json").read_text(encoding="utf-8"))
    assert paper_sha256(fx["question_ids"]) == fx["paper_sha256"]
    rev = list(reversed(fx["question_ids"]))
    assert paper_sha256(rev) != fx["paper_sha256"]  # order-sensitive fingerprint
    assert combination_key(rev) == combination_key(fx["question_ids"])  # same membership


def test_fingerprint_matches_m1_helper_if_present():
    if not m1_status()["backend.integrity.synthetic.paper_sha256"]:
        pytest.skip("PENDING: backend.integrity.synthetic not in checkout (M1 68bd00c not merged)")
    from backend.integrity.synthetic import paper_sha256 as m1_sha
    ids = [f"Q{i:04d}" for i in range(1, 91)]
    assert m1_sha(ids) == paper_sha256(ids)


def test_small_scale_composition_and_reproducibility(bank, small):
    g, papers = small
    assert composition_violations(papers, bank) == []
    again = CpSatPaperGenerator(exam_id=g.exam_id).generate(bank, 6, 2026)
    assert [p.question_ids for p in again] == [p.question_ids for p in papers[:6]]


def test_render_is_answer_free(bank, small):
    g, papers = small
    d = g.render(papers[0], bank)
    assert [q.question_id for q in d.questions] == papers[0].question_ids
    assert leaked_keys(d) == set()
    text = d.model_dump_json()
    assert all(k not in d.model_dump() for k in ("setter_id", "answer_key"))
    assert "correct_option" not in text and "difficulty" not in text


def test_invalid_and_duplicate_papers_rejected(bank, small):
    _, papers = small
    p = papers[0]
    bad_fp = p.model_copy(update={"paper_sha256": "0" * 64})
    assert any("paper_sha256" in v for v in composition_violations([bad_fp], bank))
    reordered = p.model_copy(update={"paper_id": "P9999", "question_ids": list(reversed(p.question_ids)),
                                     "paper_sha256": paper_sha256(list(reversed(p.question_ids)))})
    assert any("duplicate question combination" in v for v in composition_violations([p, reordered], bank))
    rep = make_fairness_verifier().verify([p, reordered], bank, "dup")
    assert not rep.passed and not rep.all_constraints_satisfied
    with pytest.raises(ValueError):  # shared model rejects a repeated question
        Paper.model_validate({**p.model_dump(), "question_ids": p.question_ids[:89] + [p.question_ids[0]]})


def test_r05_r06_r07_full_scale(bank, full):
    g, papers, _ = full
    assert len(papers) == 1500
    assert [p.paper_id for p in papers] == [f"P{i:04d}" for i in range(1, 1501)]
    by = {q.content.question_id: q for q in bank}
    for p in papers:
        assert len(set(p.question_ids)) == 90                                                     # R05
        assert set(Counter(by[q].content.topic_id for q in p.question_ids).values()) == {9}        # R05
        assert max(Counter(by[q].protected.setter_id for q in p.question_ids).values()) <= 6       # R06
        assert p.paper_sha256 == paper_sha256(p.question_ids)
    assert len({combination_key(p.question_ids) for p in papers}) == 1500                         # R07
    assert sum(p.question_ids == sorted(p.question_ids) for p in papers) == 0                     # randomised order


def test_full_scale_groups_index_validator(bank, full):
    g, papers, report = full
    assert len(g.last_groups) == 500 and all(len(set(x)) == 3 for x in g.last_groups)
    ov = overlap_stats(papers, g.last_groups)
    assert ov["within_group"]["max"] == 0  # proposed groups: zero shared questions
    idx = membership_index(papers)
    dist = [g.render(p, bank) for p in papers]
    res = validate_all(bank, papers, report, g.last_groups, idx, dist)
    assert res["passed"], [c for c in res["checks"] if not c["passed"]]


def test_synthetic_selection_validation(bank, full):
    """SYNTHETIC selection (one paper per proposed group) — not an M1 production assignment."""
    g, papers, _ = full
    groups = {f"C{i + 1:03d}": grp for i, grp in enumerate(g.last_groups)}
    sel = {c: grp[i % 3] for i, (c, grp) in enumerate(groups.items())}
    res = validate_selection(sel, papers, bank, candidate_groups=groups)
    assert res["passed"] and res["selected_count"] == 500
    assert all(v <= 0.5 for v in res["spreads"].values())
    bad = dict(sel)
    bad["C001"] = groups["C002"][0]
    assert not validate_selection(bad, papers, bank, candidate_groups=groups)["passed"]


def test_m1_gate_accepts_generated_papers(bank, full):
    _, papers, report = full
    try:
        run_m1_gate(papers, bank, report, exam_id=papers[0].exam_id, expected_count=1500)
    except M1Unavailable:
        pytest.skip("PENDING: backend.integrity.paper_gate not in checkout (M1 68bd00c not merged)")
