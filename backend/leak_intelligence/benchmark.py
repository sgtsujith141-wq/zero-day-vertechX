"""Benchmarking harness for GhostTrace on held-out synthetic leaks."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from backend.schemas.models import CentreAssignment, LeakItemMatchType, LeakSourceClass, Paper, PaperStatus, Question

from .attribution import attribution_score
from .investigator import GhostTraceInvestigator
from .simulator import SyntheticExamWorld, generate_synthetic_case, generate_synthetic_world
from .uncertainty import compute_ece_and_brier

DEFAULT_BENCHMARK_SCENARIOS = (
    "clean_single_paper",
    "partial_leak",
    "min_20_question_leak",
    "max_90_question_leak",
    "mixed_two_papers",
    "mixed_three_papers",
    "word_edits_10pct",
    "decoys_20pct",
    "reordered_leak",
    "setter_memory_leak",
    "fabricated_leak",
    "duplicate_questions_leak",
    "forged_paper_id_leak",
    "rare_source_questions",
)


@dataclass(frozen=True)
class BenchmarkReport:
    num_cases: int
    num_questions: int
    num_papers: int
    match_precision: float
    match_recall: float
    match_f1: float
    source_top1_accuracy: float
    source_top3_accuracy: float
    mixed_set_precision: float
    mixed_set_recall: float
    setter_accuracy: float
    fabricated_rejection_rate: float
    false_positive_attribution_rate: float
    abstention_rate: float
    mean_latency_ms: float
    ece: float
    brier_score: float
    evaluation_scope: str = "synthetic_generated_cases_only"
    calibration_interpretation: str = (
        "ECE/Brier are synthetic-set diagnostics computed on heuristic_score values (schema v1.2.0); they do not make the scores calibrated probabilities."
    )


def run_benchmark(
    *,
    world: SyntheticExamWorld | None = None,
    scenarios: Sequence[str] = DEFAULT_BENCHMARK_SCENARIOS,
    eval_seed: int = 999,
) -> BenchmarkReport:
    """Run a deterministic synthetic benchmark, not a real-world accuracy or calibration study."""
    if world is None:
        world = generate_synthetic_world(num_questions=3000, num_centres=500, seed=42)

    inv = GhostTraceInvestigator()
    # Warm index once, then measure per-case investigation latency
    tp = fp = fn = 0
    single_total = single_top1 = single_top3 = 0
    mixed_prec_sum = mixed_rec_sum = mixed_count = 0.0
    setter_total = setter_ok = 0
    fab_total = fab_rejected = fab_fp = 0
    abstained = 0
    latencies_ms: list[float] = []
    cal_preds: list[tuple[float, int]] = []

    for i, sc in enumerate(scenarios):
        case = generate_synthetic_case(world, sc, leak_id=f"LK-B{i + 1:03d}", seed=eval_seed + i)
        t0 = time.perf_counter()
        report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        # Item matching precision/recall
        for m, true_qid in zip(report.item_matches, case.ground_truth.true_question_ids):
            pred_matched = m.match_type in (LeakItemMatchType.EXACT, LeakItemMatchType.EDITED) and m.question_id is not None
            if true_qid is not None:
                if pred_matched and m.question_id == true_qid:
                    tp += 1
                elif pred_matched:
                    fp += 1
                    fn += 1
                else:
                    fn += 1
            else:
                if pred_matched:
                    fp += 1

        if report.source_class == LeakSourceClass.INCONCLUSIVE:
            abstained += 1

        pred_pids = [p.paper_id for p in report.paper_attributions]
        gt_pids = set(case.ground_truth.source_paper_ids)

        if case.ground_truth.expected_source_class == "single_paper":
            single_total += 1
            if pred_pids and pred_pids[0] in gt_pids:
                single_top1 += 1
            if any(pid in gt_pids for pid in pred_pids[:3]):
                single_top3 += 1
            if report.paper_attributions:
                top_pa = report.paper_attributions[0]
                cal_preds.append((attribution_score(top_pa), 1 if top_pa.paper_id in gt_pids else 0))

        elif case.ground_truth.expected_source_class == "mixed_papers":
            mixed_count += 1
            pset = set(pred_pids)
            if pset:
                mixed_prec_sum += len(pset & gt_pids) / len(pset)
            if gt_pids:
                mixed_rec_sum += len(pset & gt_pids) / len(gt_pids)

        elif case.ground_truth.expected_source_class == "setter_memory":
            setter_total += 1
            pred_sid = report.setter_attributions[0].setter_id if report.setter_attributions else None
            if report.source_class == LeakSourceClass.SETTER_MEMORY and pred_sid in case.ground_truth.source_setter_ids:
                setter_ok += 1

        elif case.ground_truth.expected_source_class == "fabricated":
            fab_total += 1
            if report.source_class in (LeakSourceClass.FABRICATED, LeakSourceClass.INCONCLUSIVE):
                fab_rejected += 1
            else:
                fab_fp += 1

    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    f1 = (2 * prec * rec) / max(prec + rec, 1e-9)
    ece, brier = compute_ece_and_brier(cal_preds)

    return BenchmarkReport(
        num_cases=len(scenarios),
        num_questions=len(world.bank),
        num_papers=len(world.papers),
        match_precision=round(prec, 4),
        match_recall=round(rec, 4),
        match_f1=round(f1, 4),
        source_top1_accuracy=round(single_top1 / max(single_total, 1), 4),
        source_top3_accuracy=round(single_top3 / max(single_total, 1), 4),
        mixed_set_precision=round(mixed_prec_sum / max(mixed_count, 1.0), 4),
        mixed_set_recall=round(mixed_rec_sum / max(mixed_count, 1.0), 4),
        setter_accuracy=round(setter_ok / max(setter_total, 1), 4),
        fabricated_rejection_rate=round(fab_rejected / max(fab_total, 1), 4),
        false_positive_attribution_rate=round(fab_fp / max(fab_total, 1), 4),
        abstention_rate=round(abstained / max(len(scenarios), 1), 4),
        mean_latency_ms=round(sum(latencies_ms) / max(len(latencies_ms), 1), 2),
        ece=ece,
        brier_score=brier,
    )


if __name__ == "__main__":
    rep = run_benchmark()
    print(rep)


def world_from_ghostforge_export(export_dir: str | Path) -> SyntheticExamWorld:
    """Independent evaluation world from a GhostForge export (data/ghostforge/<exam>/, gitignored).

    GhostForge (M2) questions are template families with near-identical stems, unlike the simulator's
    topic-disjoint vocabulary, so this is a harder, independently generated benchmark. Assignments are a
    clearly SYNTHETIC one-paper-per-group selection, not M1-frozen production assignments.
    Older exports carry an earlier schema_version; only that tag is rewritten to the current version.
    """
    import hashlib
    import json

    from backend.schemas.common import SCHEMA_VERSION

    root = Path(export_dir)

    def load(path: Path):
        def fix(o):
            if isinstance(o, dict):
                return {k: (SCHEMA_VERSION if k == "schema_version" else fix(v)) for k, v in o.items()}
            if isinstance(o, list):
                return [fix(v) for v in o]
            return o
        return fix(json.loads(path.read_text(encoding="utf-8")))

    bank = tuple(Question.model_validate(q) for q in load(root / "restricted" / "bank.json"))
    papers = tuple(Paper.model_validate(p) for p in load(root / "restricted" / "papers.json"))
    groups = [g["paper_ids"] for g in load(root / "reports" / "candidate_groups.json")["groups"]]
    exam_id = papers[0].exam_id
    assignments = tuple(
        CentreAssignment(
            assignment_id=f"A-SYN-{i + 1:03d}", exam_id=exam_id, centre_id=f"C{i + 1:03d}",
            candidate_paper_ids=list(g), selected_paper_id=g[i % 3], frozen=False,
            selection_commitment=hashlib.sha256(f"synthetic-selection|{exam_id}|{i}".encode()).hexdigest(),
        )
        for i, g in enumerate(groups)
    )
    chosen = {a.selected_paper_id for a in assignments}
    papers = tuple(p.model_copy(update={"status": PaperStatus.SELECTED}) if p.paper_id in chosen else p for p in papers)
    return SyntheticExamWorld(exam_id=exam_id, bank=bank, papers=papers, assignments=assignments)
