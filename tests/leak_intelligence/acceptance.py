"""Independent R19-R24 acceptance harness for GhostTrace.

Independence: the world is M2's GhostForge output (3,000-question bank, 1,500 CP-SAT papers), NOT M3's own
`simulator.py`. Leaks are built HERE from that world with known ground truth, using realistic alterations:
transcription typos, dropped/inserted filler words and synonym swaps (<= 10% of words, numbers and code
untouched), numeric "semantic" changes, plausible decoys (bank stems with altered values that do not exist in
the bank) and out-of-template fabricated items.

Everything is SYNTHETIC. The metrics are measured on this synthetic world only. They say nothing about
real-world accuracy and nothing about calibration (published scores are heuristic_score, D046).
"""

from __future__ import annotations

import random
import re
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass, field

from backend.leak_intelligence.investigator import GhostTraceInvestigator
from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import (
    CentreAssignment,
    LeakItemMatchType,
    LeakSourceClass,
    LeakSubmission,
    Paper,
    Question,
)

EXAM = "EX-ACCEPT26"
MATCHED = (LeakItemMatchType.EXACT, LeakItemMatchType.EDITED)
_PROTECTED_TOKEN = re.compile(r"[0-9`'\"=()\[\]{}:/%^×*+<>]")
_FILLERS = ("exactly", "here", "precisely", "below", "then")
_SYNONYMS = {"what": "which", "how": "in what way", "given": "assuming", "using": "applying",
             "evaluate": "compute", "find": "determine", "compute": "calculate", "number": "count",
             "minimum": "smallest", "maximum": "largest", "inserted": "added", "empty": "initially empty"}


@dataclass
class World:
    bank: list[Question]
    papers: list[Paper]
    assignments: list[CentreAssignment]
    selected: list[Paper]
    by_qid: dict[str, Question]
    setter_qids: dict[str, list[str]]
    stems: set[str]
    generation_s: float


def build_world(seed: int = 2026, num_centres: int = 500) -> World:
    from backend.paper_engine import make_paper_generator
    from backend.paper_engine.question_bank import build_bank

    t = time.perf_counter()
    bank = build_bank(seed)
    papers = make_paper_generator().generate(bank, 3 * num_centres, seed)
    gen_s = time.perf_counter() - t
    assignments = []
    for i in range(num_centres):
        cands = papers[3 * i:3 * i + 3]
        cid = f"C{i + 1:03d}"
        assignments.append(CentreAssignment(
            assignment_id=f"A-{cid}", exam_id=EXAM, centre_id=cid,
            candidate_paper_ids=[p.paper_id for p in cands],
            selection_commitment=canonical_sha256({"c": cid, "p": [p.paper_id for p in cands]}),
            selected_paper_id=cands[0].paper_id, frozen=True, frozen_at="2027-02-28T09:00:00Z",
            merkle_leaf_sha256=canonical_sha256({"leaf": cid, "sel": cands[0].paper_id})))
    setter_qids: dict[str, list[str]] = defaultdict(list)
    for q in bank:
        setter_qids[q.protected.setter_id].append(q.content.question_id)
    return World(bank, papers, assignments, [papers[3 * i] for i in range(num_centres)],
                 {q.content.question_id: q for q in bank}, dict(setter_qids),
                 {q.content.stem for q in bank}, gen_s)


# ---------------------------------------------------------------- alterations
def edit_words(stem: str, rng: random.Random, max_frac: float = 0.10) -> tuple[str, float]:
    """Meaning-preserving edits on non-numeric, non-code words. Returns (text, measured word-edit fraction)."""
    words = stem.split()
    n_edits = int(len(words) * max_frac)
    editable = [i for i, w in enumerate(words) if len(w) > 3 and not _PROTECTED_TOKEN.search(w)]
    if n_edits == 0 or not editable:
        return stem, 0.0
    out = list(words)
    for i in sorted(rng.sample(editable, min(n_edits, len(editable))), reverse=True):
        w = out[i]
        op = rng.choice(("typo", "synonym", "drop", "insert"))
        key = w.lower().strip(".,?")
        if op == "synonym" and key in _SYNONYMS:
            out[i] = _SYNONYMS[key]
        elif op == "drop":
            del out[i]
        elif op == "insert":
            out.insert(i, rng.choice(_FILLERS))
        else:  # transcription typo: swap two interior letters
            j = rng.randrange(1, len(w) - 2)
            out[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(out), min(n_edits, len(editable)) / len(words)


def change_numbers(stem: str, rng: random.Random, stems: set[str]) -> str | None:
    """Alter the numeric values of a stem (a meaning change). None if no number or result is in the bank."""
    nums = list(re.finditer(r"(?<![A-Za-z_0-9])\d+", stem))   # standalone values only (not P4, x12, alt_63)
    if not nums:
        return None
    m = rng.choice(nums)
    new = stem[:m.start()] + str(int(m.group()) + rng.randint(3, 40)) + stem[m.end():]
    return None if new in stems else new


def fabricated_item(rng: random.Random) -> str:
    subject = rng.choice(("a regional transit timetable", "a greenhouse irrigation schedule",
                          "a museum ticketing queue", "a warehouse pallet audit"))
    return (f"In the case study about {subject}, the manager recorded {rng.randint(11, 97)} anomalies. "
            f"Explain which governance control would most likely have prevented the {rng.choice(('first', 'second', 'final'))} anomaly.")


# ---------------------------------------------------------------- cases
@dataclass
class Case:
    name: str
    requirement: str
    items: list[str]
    truth: list[str | None]                 # per item: true question id, None for fabricated/decoy
    expected_class: LeakSourceClass | None  # None: no single expected class (e.g. scattered -> abstain)
    source_papers: tuple[str, ...] = ()
    source_setter: str | None = None
    edit_fractions: list[float] = field(default_factory=list)
    semantic_change_items: list[int] = field(default_factory=list)


def _paper_items(paper: Paper, n: int, rng: random.Random) -> list[str]:
    return rng.sample(list(paper.question_ids), n)


def make_cases(w: World, seed: int = 7, reps: int = 6) -> list[Case]:
    rng = random.Random(seed)
    cases: list[Case] = []
    stem = lambda q: w.by_qid[q].content.stem  # noqa: E731

    for r in range(reps):
        # R19: minimum, mid and maximum sizes from one selected paper (clean)
        for n in (20, 45, 90):
            p = rng.choice(w.selected)
            qs = _paper_items(p, n, rng)
            cases.append(Case(f"r19_clean_{n}", "R19", [stem(q) for q in qs], qs, LeakSourceClass.SINGLE_PAPER, (p.paper_id,)))
        # R20: partial leak, realistic edits <= 10% of words on every item, shuffled
        p = rng.choice(w.selected)
        qs = _paper_items(p, rng.randint(20, 40), rng)
        edited = [edit_words(stem(q), rng) for q in qs]
        cases.append(Case("r20_partial_edited", "R20", [e[0] for e in edited], qs, LeakSourceClass.SINGLE_PAPER,
                          (p.paper_id,), edit_fractions=[e[1] for e in edited]))
        # R20: semantic changes (numeric value altered) on 5 items of an otherwise clean partial leak
        p = rng.choice(w.selected)
        qs = _paper_items(p, 30, rng)
        items, truth, sem = [], [], []
        for k, q in enumerate(qs):
            alt = change_numbers(stem(q), rng, w.stems) if k < 5 else None
            items.append(alt or stem(q))
            truth.append(q if alt is None else None)  # a value-changed item is NOT the bank question
            if alt is not None:
                sem.append(k)
        cases.append(Case("r20_semantic_changes", "R20", items, truth, LeakSourceClass.SINGLE_PAPER, (p.paper_id,),
                          semantic_change_items=sem))
        # R21: 20% plausible decoys mixed with genuine items
        p = rng.choice(w.selected)
        qs = _paper_items(p, 32, rng)
        items, truth = [stem(q) for q in qs], list(qs)
        while len(items) < 40:
            d = change_numbers(stem(rng.choice(w.bank).content.question_id), rng, w.stems)
            if d:
                items.append(d)
                truth.append(None)
        order = list(range(40))
        rng.shuffle(order)
        cases.append(Case("r21_20pct_plausible_decoys", "R21", [items[i] for i in order], [truth[i] for i in order],
                          LeakSourceClass.SINGLE_PAPER, (p.paper_id,)))
        # R21: wholly fabricated (half out-of-template, half value-altered bank-like stems)
        items = [fabricated_item(rng) for _ in range(12)]
        while len(items) < 25:
            d = change_numbers(rng.choice(w.bank).content.stem, rng, w.stems)
            if d:
                items.append(d)
        cases.append(Case("r21_wholly_fabricated", "R21", items, [None] * len(items), LeakSourceClass.FABRICATED))
        # R22: setter memory -- 25 questions authored by one setter, drawn across the bank
        sid = rng.choice(sorted(w.setter_qids))
        qs = rng.sample(w.setter_qids[sid], 25)
        cases.append(Case("r22_setter_memory", "R22", [stem(q) for q in qs], qs, LeakSourceClass.SETTER_MEMORY,
                          source_setter=sid))
        # R23: one-, two- and three-paper combinations (items unique to each chosen paper)
        for k in (2, 3):
            ps = rng.sample(w.selected, k)
            sets = [set(p.question_ids) for p in ps]
            qs: list[str] = []
            for i, p in enumerate(ps):
                own = sorted(sets[i] - set().union(*(s for j, s in enumerate(sets) if j != i)))
                qs += rng.sample(own, 45 // k)
            rng.shuffle(qs)
            cases.append(Case(f"r23_mixed_{k}_papers", "R23", [stem(q) for q in qs], qs, LeakSourceClass.MIXED_PAPERS,
                              tuple(p.paper_id for p in ps)))
        # R24: scattered genuine bank items with no coherent source -> must not be forced onto a paper
        qs = rng.sample([q.content.question_id for q in w.bank], 25)
        cases.append(Case("r24_scattered_no_source", "R24", [stem(q) for q in qs], qs, None))
    return cases


# ---------------------------------------------------------------- evaluation
@dataclass
class Outcome:
    case: Case
    source_class: LeakSourceClass
    papers: list[str]
    setters: list[str]
    pred_qids: list[str | None]
    flagged: list[tuple[str, ...]]
    latency_s: float
    report: object
    bundle: object


def run(w: World, cases: list[Case]) -> list[Outcome]:
    inv = GhostTraceInvestigator()
    inv.investigate(LeakSubmission(leak_id="WARM", exam_id=EXAM, received_at="2027-03-01T10:00:00Z",
                                   items=[w.bank[i].content.stem for i in range(20)]), w.bank, w.papers, w.assignments)
    out = []
    for i, c in enumerate(cases):
        sub = LeakSubmission(leak_id=f"LK-ACC-{i:03d}", exam_id=EXAM, received_at="2027-03-01T10:00:00Z", items=c.items)
        t = time.perf_counter()
        report, bundle = inv.investigate_detailed(sub, w.bank, w.papers, w.assignments)
        dt = time.perf_counter() - t
        out.append(Outcome(c, report.source_class, [a.paper_id for a in report.paper_attributions],
                           [a.setter_id for a in report.setter_attributions],
                           [m.question_id if m.match_type in MATCHED else None for m in report.item_matches],
                           [tuple(d["meaningful_changes"]) for d in bundle.detailed_matches], dt, report, bundle))
    return out


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def metrics(outcomes: list[Outcome]) -> dict:
    tp = fp = fn = 0
    for o in outcomes:
        for truth, pred in zip(o.case.truth, o.pred_qids):
            if pred is not None and pred == truth:
                tp += 1
            elif pred is not None:
                fp += 1
            if truth is not None and pred != truth:
                fn += 1
    prec, rec = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    f1 = round(2 * prec * rec / (prec + rec), 4) if prec and rec else None

    by = defaultdict(list)
    for o in outcomes:
        by[o.case.name.rsplit("_", 1)[0] if o.case.name.startswith("r19") else o.case.name].append(o)

    single = [o for o in outcomes if o.case.expected_class == LeakSourceClass.SINGLE_PAPER]
    top1 = sum(o.source_class == LeakSourceClass.SINGLE_PAPER and o.papers[:1] == list(o.case.source_papers)
               for o in single)
    mixed = [o for o in outcomes if o.case.expected_class == LeakSourceClass.MIXED_PAPERS]
    mixed_exact = sum(o.source_class == LeakSourceClass.MIXED_PAPERS and set(o.papers) == set(o.case.source_papers)
                      for o in mixed)
    mixed_cover = sum(set(o.case.source_papers) <= set(o.papers) for o in mixed)
    setter = [o for o in outcomes if o.case.expected_class == LeakSourceClass.SETTER_MEMORY]
    setter_ok = sum(o.source_class == LeakSourceClass.SETTER_MEMORY and o.setters[:1] == [o.case.source_setter]
                    for o in setter)
    fab = [o for o in outcomes if o.case.expected_class == LeakSourceClass.FABRICATED]
    fab_rejected = sum(o.source_class in (LeakSourceClass.FABRICATED, LeakSourceClass.INCONCLUSIVE) and
                       o.source_class not in (LeakSourceClass.SINGLE_PAPER, LeakSourceClass.MIXED_PAPERS) for o in fab)
    fab_strict = sum(o.source_class == LeakSourceClass.FABRICATED for o in fab)
    definitive = (LeakSourceClass.SINGLE_PAPER, LeakSourceClass.MIXED_PAPERS)
    # a definitive attribution is a false positive if its claimed source(s) are wrong: rank-1 paper for
    # single_paper, the full coalition for mixed_papers (single reports also list runner-up papers as context)
    fp_attr = sum((o.source_class == LeakSourceClass.SINGLE_PAPER and o.papers[:1] and
                   o.papers[0] not in o.case.source_papers) or
                  (o.source_class == LeakSourceClass.MIXED_PAPERS and not set(o.papers) <= set(o.case.source_papers))
                  for o in outcomes)
    scattered = [o for o in outcomes if o.case.name == "r24_scattered_no_source"]
    sem_items = [(o, k) for o in outcomes for k in o.case.semantic_change_items]
    sem_flagged = sum(o.pred_qids[k] is None or bool(o.flagged[k]) for o, k in sem_items)
    edits = [f for o in outcomes for f in o.case.edit_fractions]
    lat = sorted(o.latency_s for o in outcomes)
    return {
        "cases": len(outcomes),
        "items": sum(len(o.case.items) for o in outcomes),
        "matching": {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "f1": f1},
        "top1_single_source_accuracy": _ratio(top1, len(single)), "single_cases": len(single),
        "mixed_exact_set_rate": _ratio(mixed_exact, len(mixed)), "mixed_all_sources_ranked_rate": _ratio(mixed_cover, len(mixed)),
        "mixed_cases": len(mixed),
        "setter_attribution_accuracy": _ratio(setter_ok, len(setter)), "setter_cases": len(setter),
        "fabricated_rejection_rate": _ratio(fab_rejected, len(fab)), "fabricated_classified_fabricated": _ratio(fab_strict, len(fab)),
        "fabricated_cases": len(fab),
        "false_positive_definitive_attributions": fp_attr,
        "inconclusive_results": sum(o.source_class == LeakSourceClass.INCONCLUSIVE for o in outcomes),
        "scattered_abstention_rate": _ratio(sum(o.source_class not in definitive for o in scattered), len(scattered)),
        "semantic_change_items": len(sem_items), "semantic_changes_flagged_or_rejected": _ratio(sem_flagged, len(sem_items)),
        "word_edit_fraction": {"max": round(max(edits), 4) if edits else None,
                               "mean": round(statistics.mean(edits), 4) if edits else None},
        "latency_s": {"median": round(statistics.median(lat), 4), "p95": round(lat[int(0.95 * (len(lat) - 1))], 4),
                      "max": round(lat[-1], 4)},
        "by_class": {k.value if k else "none": dict(sorted({c.value: sum(o.source_class == c for o in outcomes
                                                                            if o.case.expected_class == k)
                                                            for c in LeakSourceClass}.items()))
                     for k in {o.case.expected_class for o in outcomes}},
    }
