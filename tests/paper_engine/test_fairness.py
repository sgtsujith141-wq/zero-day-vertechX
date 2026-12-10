"""R08 (Rasch spread <= 0.5 at theta -1, 0, +1) and R09 (difficulty balance, exposure, overlap)."""

import math
from collections import Counter

import numpy as np

from backend.paper_engine.analytics import exposure_stats, overlap_stats
from backend.paper_engine.config import STRATA_CENTRES
from backend.paper_engine.fairness import RaschFairnessVerifier
from backend.paper_engine.rasch import expected_score, p_correct
from backend.schemas.models import FairnessReport


def test_rasch_formula():
    assert p_correct(0.0, 0.0) == 0.5
    assert math.isclose(float(p_correct(1.0, 0.0)), 1 / (1 + math.exp(-1)))
    assert math.isclose(expected_score(-1.0, [0.0, 1.0, -2.0]),
                        sum(1 / (1 + math.exp(-(-1 - b))) for b in (0.0, 1.0, -2.0)))


def test_r08_global_spread_full_scale(bank, full):
    _, papers, report = full
    assert isinstance(report, FairnessReport) and report.passed and report.all_constraints_satisfied
    assert {s.ability for s in report.spreads} == {-1.0, 0.0, 1.0}
    by = {q.content.question_id: q.protected.difficulty for q in bank}
    for s in report.spreads:  # independent pure-Python recomputation
        es = [math.fsum(1 / (1 + math.exp(-(s.ability - by[q]))) for q in p.question_ids) for p in papers]
        assert math.isclose(max(es) - min(es), s.spread, abs_tol=1e-9)
        assert s.spread <= 0.5
    assert sorted(report.paper_ids) == sorted(p.paper_id for p in papers)
    assert report.max_setter_questions_in_any_paper <= 6


def test_verifier_detects_unfair_papers(bank, full):
    _, papers, _ = full
    easy = sorted(bank, key=lambda q: q.protected.difficulty)
    # A paper made of the easiest 9 per topic vs a normal paper -> spread far above 0.5.
    from backend.paper_engine.fingerprints import paper_sha256
    from backend.schemas.models import Paper
    per_topic = {}
    for q in easy:
        per_topic.setdefault(q.content.topic_id, [])
        if len(per_topic[q.content.topic_id]) < 9:
            per_topic[q.content.topic_id].append(q)
    qs = [q for v in per_topic.values() for q in v]
    ids = [q.content.question_id for q in qs]
    unfair = Paper(paper_id="P9999", exam_id=papers[0].exam_id, question_ids=ids,
                   topic_counts=dict(Counter(q.content.topic_id for q in qs)),
                   setter_counts=dict(Counter(q.protected.setter_id for q in qs)),
                   generator_version="test", generation_seed=0, paper_sha256=paper_sha256(ids))
    rep = RaschFairnessVerifier().verify([papers[0], unfair], bank, "unfair")
    assert not rep.passed
    assert max(s.spread for s in rep.spreads) > 0.5


def test_r09_difficulty_balance_exposure_overlap(bank, full):
    g, papers, report = full
    by = {q.content.question_id: q for q in bank}
    # Difficulty balance: every paper takes one question from each of the 9 strata in every topic.
    for p in papers[::50]:
        strata = Counter(min(range(9), key=lambda s: abs(by[q].protected.difficulty - STRATA_CENTRES[s]))
                         for q in p.question_ids)
        assert set(strata.values()) == {10}
    ex = exposure_stats(papers, bank)
    qe, se = ex["question_exposure"], ex["setter_exposure"]
    assert qe["expected_mean"] == 45 and math.isclose(qe["mean"], 45)
    assert qe["max_question_reuse"] == report.max_question_reuse <= 50  # balanced reuse (target 45)
    assert qe["unused_questions"] == 0
    assert se["max_in_any_paper"] <= 6 and se["expected_mean"] == 3375
    assert se["max"] - se["min"] <= 0.05 * 3375  # controlled setter exposure
    ov = overlap_stats(papers, g.last_groups)
    assert ov["all_pairs"]["pairs"] == 1500 * 1499 // 2
    assert report.max_pairwise_overlap == ov["all_pairs"]["max"]
    assert np.isclose(report.mean_pairwise_overlap, ov["all_pairs"]["mean"])
