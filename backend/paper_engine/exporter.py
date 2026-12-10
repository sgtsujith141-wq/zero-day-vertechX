"""Artifact export + end-to-end pipeline. All output goes under data/ghostforge/<exam_id>/ (data/ is gitignored).

restricted/  CENTRAL-ONLY: bank (incl. answers), answer key, papers, forensic index, ingest request,
             pre-release answer-free payloads (still confidential before release time T).
reports/     aggregates only (no question text, no answers): fairness report, groups, analytics, performance, validation.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Sequence

from backend.schemas.models import FairnessReport, Paper, Question

from .analytics import bank_summary, exposure_stats, overlap_stats
from .config import DATA_DIR, GENERATOR_VERSION
from .fairness import RaschFairnessVerifier
from .fingerprints import combination_sha256, membership_index
from .generator import CpSatPaperGenerator
from .integration import M1Unavailable, ingest_request, run_m1_gate
from .question_bank import build_bank, validate_bank
from .validator import validate_all


def _w(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def forensic_index(bank: Sequence[Question], papers: Sequence[Paper]) -> dict:
    portfolios: dict[str, list[str]] = {}
    for q in bank:
        portfolios.setdefault(q.protected.setter_id, []).append(q.content.question_id)
    idx = membership_index(papers)
    return {
        "classification": "CENTRAL-ONLY",
        "scope": "candidate_papers",
        "questions": {q.content.question_id: {"topic_id": q.content.topic_id, "setter_id": q.protected.setter_id,
                                              "stem": q.content.stem} for q in bank},
        "setter_portfolios": {s: sorted(v) for s, v in sorted(portfolios.items())},
        "papers": {p.paper_id: {"question_ids": list(p.question_ids), "paper_sha256": p.paper_sha256,
                                "combination_sha256": combination_sha256(p.question_ids)} for p in papers},
        "question_to_papers": idx,
        "question_exposure": {q: len(v) for q, v in idx.items()},
    }


def run_pipeline(exam_id: str, seed: int, num_papers: int = 1500, out_dir: Path | None = None,
                 write_distributed: bool = True) -> dict:
    out = Path(out_dir or DATA_DIR / exam_id)
    perf: dict = {"generator_version": GENERATOR_VERSION, "seed": seed, "num_papers": num_papers}
    t_all = time.perf_counter()

    t = time.perf_counter()
    bank = build_bank(seed)
    perf["bank_generation_seconds"] = round(time.perf_counter() - t, 3)
    bank_errs = validate_bank(bank)

    gen = CpSatPaperGenerator(exam_id=exam_id)
    papers = gen.generate(bank, num_papers, seed)
    perf.update({k: v for k, v in gen.last_run.items() if k not in perf})

    t = time.perf_counter()
    report = RaschFairnessVerifier().verify(papers, bank, f"FR-{exam_id}-{seed}")
    perf["fairness_verification_seconds"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    groups = gen.last_groups
    index = membership_index(papers)
    distributed = [gen.render(p, bank) for p in papers]
    expected_groups = num_papers // 3
    validation = validate_all(bank, papers, report, groups, index, distributed,
                              expected_papers=num_papers, expected_groups=expected_groups)
    validation["bank_errors"] = bank_errs
    perf["independent_validation_seconds"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    try:
        run_m1_gate(papers, bank, report, exam_id=exam_id, expected_count=num_papers)
        gate = {"status": "PASSED"}
    except M1Unavailable as e:
        gate = {"status": "UNAVAILABLE", "detail": str(e)}
    except Exception as e:  # gate rejection
        gate = {"status": "REJECTED", "detail": f"{type(e).__name__}: {e}"}
    perf["m1_gate_seconds"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    r, rep = out / "restricted", out / "reports"
    _w(r / "bank.json", [q.model_dump(mode="json") for q in bank])
    _w(r / "answer_key.json", {q.content.question_id: q.protected.correct_option.value for q in bank})
    _w(r / "papers.json", [p.model_dump(mode="json") for p in papers])
    _w(r / "forensic_index.json", forensic_index(bank, papers))
    _w(r / "ingest_request.json", ingest_request(exam_id, bank, papers, report, groups))
    if write_distributed:
        (r / "distributed_papers.jsonl").write_text(
            "\n".join(json.dumps(d.model_dump(mode="json"), ensure_ascii=False) for d in distributed), encoding="utf-8")
    _w(rep / "fairness_report.json", report.model_dump(mode="json"))
    _w(rep / "candidate_groups.json", {
        "note": "Overlap-minimised triples. Pass as candidate_groups to M1 ingest (D036) so each triple goes to one centre.",
        "groups": [{"group_id": f"G{i + 1:03d}", "paper_ids": g} for i, g in enumerate(groups)]})
    ov = overlap_stats(papers, groups)
    ex = exposure_stats(papers, bank)
    perf["export_seconds"] = round(time.perf_counter() - t, 3)
    perf["total_pipeline_seconds"] = round(time.perf_counter() - t_all, 3)
    analytics = {
        "exam_id": exam_id, "status": "generated", "bank": bank_summary(bank),
        "candidate_paper_count": len(papers), "proposed_group_count": len(groups), "final_selected_count": None,
        "spreads": {str(s.ability): {"min": s.min_expected_score, "max": s.max_expected_score, "spread": s.spread}
                    for s in report.spreads},
        "fairness_passed": report.passed, "overlap": ov, "exposure": ex,
        "validation_passed": validation["passed"], "m1_gate": gate["status"], "sqlite_ingestion": "isolated test: tests/paper_engine/test_sqlite_ingest.py (production ingestion is M1-run)",
        "performance": perf,
    }
    _w(rep / "analytics.json", analytics)
    _w(rep / "performance.json", perf)
    _w(rep / "validation.json", {**validation, "m1_gate": gate})
    return {"out_dir": str(out), "validation_passed": validation["passed"], "fairness_passed": report.passed,
            "m1_gate": gate, "perf": perf, "spreads": analytics["spreads"], "overlap": ov,
            "exposure": {k: v for k, v in ex["question_exposure"].items()},
            "setter_exposure": {k: v for k, v in ex["setter_exposure"].items() if k != "per_setter"},
            "failed_checks": [c["check"] for c in validation["checks"] if not c["passed"]], "bank_errors": bank_errs}
