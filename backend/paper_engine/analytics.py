"""Overlap, exposure and selection analytics (R09). Aggregates only: no question text or answers."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Mapping, Sequence

import numpy as np

from backend.schemas.models import CentreAssignment, Paper, Question

from .config import ABILITY_LEVELS, MAX_EXPECTED_SCORE_SPREAD, QUESTIONS_PER_PAPER, STRATA_CENTRES, TOPICS


def _incidence(papers: Sequence[Paper], qids: Sequence[str]) -> np.ndarray:
    col = {q: i for i, q in enumerate(qids)}
    A = np.zeros((len(papers), len(qids)), dtype=np.float32)
    for r, p in enumerate(papers):
        A[r, [col[q] for q in p.question_ids]] = 1.0
    return A


def _summ(v: np.ndarray) -> dict:
    if v.size == 0:
        return {"pairs": 0}
    jac = v / (2 * QUESTIONS_PER_PAPER - v)
    return {
        "pairs": int(v.size),
        "mean": round(float(v.mean()), 4),
        "max": int(v.max()),
        "min": int(v.min()),
        "p50": float(np.percentile(v, 50)),
        "p90": float(np.percentile(v, 90)),
        "p99": float(np.percentile(v, 99)),
        "mean_jaccard": round(float(jac.mean()), 5),
        "max_jaccard": round(float(jac.max()), 5),
    }


def overlap_stats(papers: Sequence[Paper], groups: Sequence[Sequence[str]] | None = None) -> dict:
    """Pairwise shared-question counts via incidence-matrix product (no matrix is exported)."""
    qids = sorted({q for p in papers for q in p.question_ids})
    A = _incidence(papers, qids)
    O = np.rint(A @ A.T).astype(np.int32)
    iu = np.triu_indices(len(papers), k=1)
    allv = O[iu]
    out = {"all_pairs": _summ(allv)}
    if groups:
        row = {p.paper_id: i for i, p in enumerate(papers)}
        within_mask = np.zeros_like(O, dtype=bool)
        for g in groups:
            ix = [row[p] for p in g if p in row]
            for a in ix:
                for b in ix:
                    if a != b:
                        within_mask[a, b] = True
        wm = within_mask[iu]
        out["within_group"] = _summ(allv[wm])
        out["cross_group"] = _summ(allv[~wm])
    return out


def exposure_stats(papers: Sequence[Paper], bank: Sequence[Question]) -> dict:
    by_id = {q.content.question_id: q for q in bank}
    qcount = Counter(q for p in papers for q in p.question_ids)
    counts = np.array([qcount.get(q, 0) for q in sorted(by_id)], dtype=np.float64)
    total = int(counts.sum())
    setter_tot: Counter = Counter()
    setter_papers: Counter = Counter()
    setter_max: dict[str, int] = defaultdict(int)
    for p in papers:
        c = Counter(by_id[q].protected.setter_id for q in p.question_ids)
        for s, k in c.items():
            setter_tot[s] += k
            setter_papers[s] += 1
            setter_max[s] = max(setter_max[s], k)
    st = np.array(list(setter_tot.values()), dtype=np.float64) if setter_tot else np.zeros(1)
    return {
        "question_exposure": {
            "expected_mean": len(papers) * QUESTIONS_PER_PAPER / max(len(bank), 1),
            "min": int(counts.min()), "max": int(counts.max()), "mean": round(float(counts.mean()), 4),
            "std": round(float(counts.std()), 4), "unused_questions": int((counts == 0).sum()),
            "max_question_reuse": int(counts.max()),
        },
        "setter_exposure": {
            "expected_mean": total / max(len({q.protected.setter_id for q in bank}), 1),
            "min": int(st.min()), "max": int(st.max()), "mean": round(float(st.mean()), 2), "std": round(float(st.std()), 2),
            "max_in_any_paper": max(setter_max.values()) if setter_max else 0,
            "per_setter": {s: {"appearances": setter_tot[s], "pct": round(100 * setter_tot[s] / total, 3),
                               "papers": setter_papers[s], "max_in_one_paper": setter_max[s]} for s in sorted(setter_tot)},
        },
    }


def bank_summary(bank: Sequence[Question]) -> dict:
    """Aggregate bank metadata for dashboards (counts/histograms only)."""
    b = np.array([q.protected.difficulty for q in bank])
    edges = [c - 0.25 for c in STRATA_CENTRES] + [STRATA_CENTRES[-1] + 0.25]
    hist, _ = np.histogram(b, bins=edges)
    return {
        "question_count": len(bank),
        "topic_counts": dict(sorted(Counter(q.content.topic_id for q in bank).items())),
        "topic_names": TOPICS,
        "setter_counts": dict(sorted(Counter(q.protected.setter_id for q in bank).items())),
        "difficulty": {"min": float(b.min()), "max": float(b.max()), "mean": round(float(b.mean()), 4),
                       "strata_centres": list(STRATA_CENTRES), "strata_histogram": hist.tolist()},
    }


def validate_selection(
    assignments: Sequence[CentreAssignment] | Mapping[str, str],
    papers: Sequence[Paper],
    bank: Sequence[Question],
    expected: int = 500,
    candidate_groups: Mapping[str, Sequence[str]] | None = None,
) -> dict:
    """Validate a final one-paper-per-centre selection (M1 owns selection; this only checks it).

    assignments: real M1 CentreAssignment records, or a {centre_id: paper_id} mapping
    (with candidate_groups {centre_id: [3 paper ids]}) for clearly-labelled synthetic tests.
    """
    from .fairness import RaschFairnessVerifier

    if isinstance(assignments, Mapping):
        sel = dict(assignments)
        cand = {c: list(v) for c, v in (candidate_groups or {}).items()}
    else:
        sel = {a.centre_id: a.selected_paper_id for a in assignments}
        cand = {a.centre_id: list(a.candidate_paper_ids) for a in assignments}
    by_pid = {p.paper_id: p for p in papers}
    errs: list[str] = []
    if len(sel) != expected:
        errs.append(f"expected {expected} centres, got {len(sel)}")
    if len(set(sel.values())) != len(sel):
        errs.append("a paper is selected for more than one centre")
    missing = [p for p in sel.values() if p not in by_pid]
    if missing:
        errs.append(f"{len(missing)} selected papers are not in the candidate collection")
    for c, p in sel.items():
        if c in cand and p not in cand[c]:
            errs.append(f"{c}: selected {p} not among its candidates")
    if not cand:
        errs.append("no candidate groups supplied; group membership not verifiable")
    chosen = [by_pid[p] for p in sel.values() if p in by_pid]
    report = RaschFairnessVerifier().verify(chosen, bank, "selection-check") if chosen else None
    spreads = {str(s.ability): s.spread for s in report.spreads} if report else {}
    ok = not errs and report is not None and report.passed
    return {
        "passed": ok,
        "errors": errs,
        "selected_count": len(sel),
        "spreads": spreads,
        "max_allowed_spread": MAX_EXPECTED_SCORE_SPREAD,
        "composition_ok": bool(report and report.all_constraints_satisfied),
        "exposure": exposure_stats(chosen, bank) if chosen else {},
        "overlap": overlap_stats(chosen)["all_pairs"] if len(chosen) > 1 else {},
        "abilities": list(ABILITY_LEVELS),
    }
