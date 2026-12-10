"""Independent full-scale validator. Deliberately re-implements every check in plain Python
(math.exp, sets, Counter) rather than reusing the generator/verifier code paths.
Returns machine-readable results; the CLI exits non-zero on any mandatory failure.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from typing import Any, Iterable, Sequence

from backend.schemas.canonical import canonical_sha256
from backend.schemas.common import (
    ABILITY_LEVELS,
    CANDIDATES_PER_CENTRE,
    MAX_EXPECTED_SCORE_SPREAD,
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
    NUM_CANDIDATE_PAPERS,
    NUM_CENTRES,
    NUM_QUESTIONS,
    NUM_SETTERS,
    NUM_TOPICS,
    QUESTIONS_PER_PAPER,
    QUESTIONS_PER_SETTER,
    QUESTIONS_PER_TOPIC_PER_PAPER,
)
from backend.schemas.models import DistributedPaper, FairnessReport, Paper, Question

FORBIDDEN_KEYS = {"correct_option", "difficulty", "setter_id", "protected", "content_sha256", "answer", "answer_key"}


def _keys(obj: Any) -> Iterable[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def leaked_keys(payload: DistributedPaper | dict) -> set[str]:
    d = payload.model_dump(mode="json") if isinstance(payload, DistributedPaper) else payload
    return set(_keys(d)) & FORBIDDEN_KEYS


def validate_all(
    bank: Sequence[Question],
    papers: Sequence[Paper],
    report: FairnessReport | None = None,
    groups: Sequence[Sequence[str]] | None = None,
    index: dict[str, list[str]] | None = None,
    distributed: Iterable[DistributedPaper | dict] | None = None,
    expected_papers: int = NUM_CANDIDATE_PAPERS,
    expected_groups: int = NUM_CENTRES,
) -> dict:
    checks: list[dict] = []

    def chk(name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    # ---- bank
    q = {x.content.question_id: x for x in bank}
    chk("bank.count_3000_unique", len(bank) == NUM_QUESTIONS and len(q) == NUM_QUESTIONS, len(q))
    tc = Counter(x.content.topic_id for x in bank)
    chk("bank.10_topics", len(tc) == NUM_TOPICS, sorted(tc))
    chk("bank.300_per_topic", set(tc.values()) == {NUM_QUESTIONS // NUM_TOPICS}, dict(tc))
    sc = Counter(x.protected.setter_id for x in bank)
    chk("bank.40_setters_x_75", len(sc) == NUM_SETTERS and set(sc.values()) == {QUESTIONS_PER_SETTER}, len(sc))
    chk("bank.difficulty_in_range", all(math.isfinite(x.protected.difficulty) and -4 <= x.protected.difficulty <= 4 for x in bank))
    chk("bank.content_fingerprints", all(canonical_sha256(x.content) == x.protected.content_sha256 for x in bank))
    chk("bank.unique_stems", len({x.content.stem for x in bank}) == len(bank))
    chk("bank.4_distinct_options", all(len({o.text for o in x.content.options}) == 4 for x in bank))

    # ---- papers
    chk("papers.count", len(papers) == expected_papers, len(papers))
    chk("papers.unique_ids", len({p.paper_id for p in papers}) == len(papers))
    chk("papers.single_exam_id", len({p.exam_id for p in papers}) == 1, sorted({p.exam_id for p in papers}))
    known = all(all(i in q for i in p.question_ids) for p in papers)
    chk("papers.questions_exist_in_bank", known)
    if not known:
        return {"passed": False, "checks": checks}
    chk("papers.90_unique_questions", all(len(set(p.question_ids)) == len(p.question_ids) == QUESTIONS_PER_PAPER for p in papers))
    chk("papers.total_marks_90", all(len(p.question_ids) * 1 == 90 for p in papers))
    chk("papers.9_per_topic", all(
        set(Counter(q[i].content.topic_id for i in p.question_ids).values()) == {QUESTIONS_PER_TOPIC_PER_PAPER}
        and len({q[i].content.topic_id for i in p.question_ids}) == NUM_TOPICS for p in papers))
    worst_setter = max(max(Counter(q[i].protected.setter_id for i in p.question_ids).values()) for p in papers)
    chk("papers.max_6_per_setter", worst_setter <= MAX_QUESTIONS_PER_SETTER_PER_PAPER, worst_setter)
    combos = {",".join(sorted(p.question_ids)) for p in papers}
    chk("papers.distinct_combinations", len(combos) == len(papers), len(combos))
    chk("papers.fingerprints", all(
        hashlib.sha256(",".join(p.question_ids).encode("utf-8")).hexdigest() == p.paper_sha256 for p in papers))
    sorted_order = sum(1 for p in papers if list(p.question_ids) == sorted(p.question_ids))
    chk("papers.order_randomised", sorted_order <= max(1, len(papers) // 100), {"papers_in_sorted_order": sorted_order})

    # ---- Rasch (full precision, independent math.exp implementation)
    spreads = {}
    for t in ABILITY_LEVELS:
        es = [math.fsum(1.0 / (1.0 + math.exp(-(t - q[i].protected.difficulty))) for i in p.question_ids) for p in papers]
        spreads[str(t)] = {"min": min(es), "max": max(es), "spread": max(es) - min(es)}
    chk("fairness.global_spread_le_0.5", all(v["spread"] <= MAX_EXPECTED_SCORE_SPREAD for v in spreads.values()), spreads)

    # ---- report
    if report is not None:
        chk("report.exam_id", report.exam_id == papers[0].exam_id)
        chk("report.covers_all_papers", sorted(report.paper_ids) == sorted(p.paper_id for p in papers))
        chk("report.passed_true", report.passed)
        rs = {str(s.ability): s.spread for s in report.spreads}
        chk("report.spreads_match_recomputed", all(abs(rs.get(k, 1e9) - v["spread"]) < 1e-9 for k, v in spreads.items()))

    # ---- groups
    if groups is not None:
        flat = [p for g in groups for p in g]
        chk("groups.count", len(groups) == expected_groups, len(groups))
        chk("groups.three_distinct_each", all(len(set(g)) == len(g) == CANDIDATES_PER_CENTRE for g in groups))
        chk("groups.partition_of_candidates", sorted(flat) == sorted(p.paper_id for p in papers))

    # ---- membership index
    if index is not None:
        recomputed: dict[str, set[str]] = {}
        for p in papers:
            for i in p.question_ids:
                recomputed.setdefault(i, set()).add(p.paper_id)
        chk("index.matches_papers", {k: set(v) for k, v in index.items()} == recomputed)

    # ---- distributed payloads
    if distributed is not None:
        n, leaks = 0, set()
        for d in distributed:
            n += 1
            leaks |= leaked_keys(d)
            text = json.dumps(d.model_dump(mode="json") if isinstance(d, DistributedPaper) else d)
            if '"correct_option"' in text or '"difficulty"' in text:
                leaks.add("raw-text")
        chk("distributed.answer_free", not leaks and n == len(papers), {"payloads": n, "leaked": sorted(leaks)})

    return {"passed": all(c["passed"] for c in checks), "checks": checks, "spreads": spreads}
