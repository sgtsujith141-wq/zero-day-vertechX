"""RaschFairnessVerifier — implements backend.core.interfaces.FairnessVerifier.

Recomputes everything from the bank; trusts no generator claim. passed is derived,
never hard-coded.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Sequence

import numpy as np

from backend.schemas.models import AbilitySpread, ExpectedScore, FairnessReport, Paper, Question

from .analytics import overlap_stats
from .config import (
    ABILITY_LEVELS,
    GENERATOR_VERSION,
    MAX_EXPECTED_SCORE_SPREAD,
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
    NUM_TOPICS,
    QUESTIONS_PER_PAPER,
    QUESTIONS_PER_TOPIC_PER_PAPER,
)
from .fingerprints import combination_key, paper_sha256
from .rasch import expected_scores_matrix

LIMITATION = ("Difficulty parameters are synthetic prototype estimates (template-complexity strata), not "
              "calibrated on real candidate responses; fairness is Rasch-model-based only.")


def composition_violations(papers: Sequence[Paper], bank: Sequence[Question]) -> list[str]:
    by_id = {q.content.question_id: q for q in bank}
    v: list[str] = []
    if len({p.paper_id for p in papers}) != len(papers):
        v.append("duplicate paper_id")
    if len({combination_key(p.question_ids) for p in papers}) != len(papers):
        v.append("duplicate question combination (order-independent)")
    if len({p.exam_id for p in papers}) > 1:
        v.append("papers span multiple exam_ids")
    for p in papers:
        ids = p.question_ids
        if any(q not in by_id for q in ids):
            v.append(f"{p.paper_id}: unknown question id")
            continue
        if len(ids) != QUESTIONS_PER_PAPER or len(set(ids)) != QUESTIONS_PER_PAPER:
            v.append(f"{p.paper_id}: not {QUESTIONS_PER_PAPER} unique questions")
        tc = Counter(by_id[q].content.topic_id for q in ids)
        if len(tc) != NUM_TOPICS or any(c != QUESTIONS_PER_TOPIC_PER_PAPER for c in tc.values()):
            v.append(f"{p.paper_id}: topic counts {dict(tc)}")
        sc = Counter(by_id[q].protected.setter_id for q in ids)
        if max(sc.values()) > MAX_QUESTIONS_PER_SETTER_PER_PAPER:
            v.append(f"{p.paper_id}: setter cap exceeded")
        if dict(tc) != dict(p.topic_counts) or dict(sc) != dict(p.setter_counts):
            v.append(f"{p.paper_id}: claimed counts differ from recomputed")
        if paper_sha256(ids) != p.paper_sha256:
            v.append(f"{p.paper_id}: paper_sha256 mismatch")
    return v


class RaschFairnessVerifier:
    def __init__(self, include_per_paper_scores: bool = True) -> None:
        self.include_per_paper_scores = include_per_paper_scores

    def verify(self, papers: Sequence[Paper], bank: Sequence[Question], report_id: str) -> FairnessReport:
        by_id = {q.content.question_id: i for i, q in enumerate(bank)}
        b = np.array([q.protected.difficulty for q in bank], dtype=np.float64)
        violations = composition_violations(papers, bank)
        valid = [p for p in papers if all(q in by_id for q in p.question_ids)]
        idx = np.array([[by_id[q] for q in p.question_ids] for p in valid], dtype=np.int64)
        E = expected_scores_matrix(idx, b)  # full float64 precision
        spreads = []
        for k, t in enumerate(ABILITY_LEVELS):
            mn, mx = float(E[k].min()), float(E[k].max())
            spreads.append(AbilitySpread(ability=t, min_expected_score=mn, max_expected_score=mx, spread=mx - mn))
        setter_of = {q.content.question_id: q.protected.setter_id for q in bank}
        max_setter = max(max(Counter(setter_of[q] for q in p.question_ids).values()) for p in valid)
        reuse = Counter(q for p in valid for q in p.question_ids)
        ov = overlap_stats(valid)["all_pairs"] if len(valid) > 1 else {"max": 0, "mean": 0.0}
        all_ok = not violations and len(valid) == len(papers)
        passed = all_ok and all(s.spread <= MAX_EXPECTED_SCORE_SPREAD for s in spreads)
        scores = []
        if self.include_per_paper_scores:
            scores = [ExpectedScore(paper_id=p.paper_id, ability=t, expected_score=float(E[k, r]))
                      for r, p in enumerate(valid) for k, t in enumerate(ABILITY_LEVELS)]
        return FairnessReport(
            report_id=report_id[:64],
            exam_id=papers[0].exam_id,
            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            paper_ids=[p.paper_id for p in papers],
            spreads=spreads,
            expected_scores=scores,
            max_setter_questions_in_any_paper=max_setter,
            max_question_reuse=max(reuse.values()),
            max_pairwise_overlap=int(ov["max"]),
            mean_pairwise_overlap=float(ov["mean"]),
            all_constraints_satisfied=all_ok,
            passed=passed,
            notes=[f"verifier: {GENERATOR_VERSION} RaschFairnessVerifier", LIMITATION] + violations[:20],
        )
