"""M1 trust-boundary gate for papers coming from GhostForge (M2) or fixtures.

Independently re-validates everything M1 relies on before allocation/freeze.
This is an ACCEPTANCE CHECK, not Member 2's generator or verifier; passing it
does not mark R03–R09 implemented.
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from backend.schemas.common import (
    ABILITY_LEVELS,
    MAX_EXPECTED_SCORE_SPREAD,
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
    NUM_CANDIDATE_PAPERS,
    NUM_QUESTIONS,
    NUM_SETTERS,
    NUM_TOPICS,
    QUESTIONS_PER_PAPER,
    QUESTIONS_PER_SETTER,
    QUESTIONS_PER_TOPIC_PER_PAPER,
)
from backend.schemas.models import DistributedPaper, FairnessReport, Paper, Question

from .synthetic import paper_sha256


class GateError(Exception):
    def __init__(self, failures: list[str]):
        super().__init__("; ".join(failures[:10]) + (f" (+{len(failures) - 10} more)" if len(failures) > 10 else ""))
        self.failures = failures


def rasch_expected(difficulties: list[float], theta: float) -> float:
    return sum(1.0 / (1.0 + math.exp(-(theta - b))) for b in difficulties)


def validate_bank(bank: list[Question]) -> list[str]:
    f = []
    ids = [q.content.question_id for q in bank]
    if len(bank) != NUM_QUESTIONS or len(set(ids)) != NUM_QUESTIONS:
        f.append(f"bank must have {NUM_QUESTIONS} unique questions (got {len(set(ids))})")
    if len({q.content.topic_id for q in bank}) != NUM_TOPICS:
        f.append("bank must span exactly 10 topics")
    per_setter = Counter(q.protected.setter_id for q in bank)
    if len(per_setter) != NUM_SETTERS or any(c != QUESTIONS_PER_SETTER for c in per_setter.values()):
        f.append("bank must have exactly 40 setters x 75 questions")
    return f


def validate_papers(papers: list[Paper], bank: list[Question], report: FairnessReport, *, exam_id: str,
                    expected_count: int = NUM_CANDIDATE_PAPERS) -> dict:
    """Raise GateError listing every failure; return measured statistics on success."""
    f = validate_bank(bank)
    by_id = {q.content.question_id: q for q in bank}
    if len(papers) != expected_count:
        f.append(f"expected {expected_count} candidate papers, got {len(papers)}")
    if len({p.paper_id for p in papers}) != len(papers):
        f.append("duplicate paper ids")
    sets, hashes = set(), set()
    spreads = {t: [] for t in ABILITY_LEVELS}
    for p in papers:
        if p.exam_id != exam_id:
            f.append(f"{p.paper_id}: wrong exam")
            continue
        missing = [q for q in p.question_ids if q not in by_id]
        if missing:
            f.append(f"{p.paper_id}: {len(missing)} questions not in bank")
            continue
        qs = [by_id[q] for q in p.question_ids]
        topics = Counter(q.content.topic_id for q in qs)
        if len(topics) != NUM_TOPICS or any(c != QUESTIONS_PER_TOPIC_PER_PAPER for c in topics.values()):
            f.append(f"{p.paper_id}: topic composition invalid")
        setters = Counter(q.protected.setter_id for q in qs)
        if max(setters.values()) > MAX_QUESTIONS_PER_SETTER_PER_PAPER:
            f.append(f"{p.paper_id}: setter limit exceeded")
        if dict(setters) != dict(p.setter_counts) or dict(topics) != dict(p.topic_counts):
            f.append(f"{p.paper_id}: claimed counts differ from bank")
        if p.paper_sha256 != paper_sha256(p.question_ids):
            f.append(f"{p.paper_id}: paper_sha256 mismatch")
        key = frozenset(p.question_ids)
        if key in sets or p.paper_sha256 in hashes:
            f.append(f"{p.paper_id}: not distinct")
        sets.add(key)
        hashes.add(p.paper_sha256)
        diffs = [q.protected.difficulty for q in qs]
        for t in ABILITY_LEVELS:
            spreads[t].append(rasch_expected(diffs, t))
    measured = {str(t): (max(v) - min(v) if v else None) for t, v in spreads.items()}
    for t, s in measured.items():
        if s is None or s > MAX_EXPECTED_SCORE_SPREAD + 1e-9:
            f.append(f"independent Rasch spread at theta={t} is {s} (> {MAX_EXPECTED_SCORE_SPREAD})")
    if report.exam_id != exam_id or not report.passed:
        f.append("fairness report missing, failed, or for another exam")
    if set(report.paper_ids) != {p.paper_id for p in papers}:
        f.append("fairness report does not cover exactly the submitted papers")
    if f:
        raise GateError(f)
    return {"papers": len(papers), "rasch_spread": measured, "generator_versions": sorted({p.generator_version for p in papers})}


def overlap_stats(papers: list[Paper]) -> dict:
    index = {f"Q{i + 1:04d}": i for i in range(NUM_QUESTIONS)}
    m = np.zeros((len(papers), NUM_QUESTIONS), dtype=np.int32)
    for r, p in enumerate(papers):
        m[r, [index[q] for q in p.question_ids]] = 1
    ov = m @ m.T
    iu = np.triu_indices(len(papers), k=1)
    pair = ov[iu]
    return {"max_pairwise_overlap": int(pair.max()) if pair.size else 0,
            "mean_pairwise_overlap": float(pair.mean()) if pair.size else 0.0,
            "max_question_reuse": int(m.sum(axis=0).max())}


def render_for_distribution(paper: Paper, bank_by_id: dict[str, Question]) -> DistributedPaper:
    """Strip ALL protected metadata (R25): only QuestionContent leaves the central authority."""
    return DistributedPaper(paper_id=paper.paper_id, exam_id=paper.exam_id,
                            questions=[bank_by_id[q].content for q in paper.question_ids])


def synthetic_fairness_report(papers: list[Paper], bank: list[Question], exam_id: str, generated_at: str) -> FairnessReport:
    """Honestly computed Rasch report over SYNTHETIC papers (labelled as such)."""
    by_id = {q.content.question_id: q for q in bank}
    spreads = []
    for t in ABILITY_LEVELS:
        vals = [rasch_expected([by_id[q].protected.difficulty for q in p.question_ids], t) for p in papers]
        spreads.append({"ability": t, "min_expected_score": min(vals), "max_expected_score": max(vals),
                        "spread": max(vals) - min(vals)})
    ov = overlap_stats(papers)
    ok = all(s["spread"] <= MAX_EXPECTED_SCORE_SPREAD for s in spreads)
    return FairnessReport(
        report_id=f"FR-SYN-{exam_id}", exam_id=exam_id, generated_at=generated_at,
        paper_ids=[p.paper_id for p in papers], spreads=spreads,
        max_setter_questions_in_any_paper=max(max(p.setter_counts.values()) for p in papers),
        max_question_reuse=ov["max_question_reuse"], max_pairwise_overlap=ov["max_pairwise_overlap"],
        mean_pairwise_overlap=ov["mean_pairwise_overlap"], all_constraints_satisfied=ok, passed=ok,
        notes=["SYNTHETIC-FIXTURE: computed by M1 adapter over synthetic papers; not GhostForge (M2) output."])
