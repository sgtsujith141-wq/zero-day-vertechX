"""GhostForge CLI.  Usage (Windows):  .venv\\Scripts\\python -m backend.paper_engine.cli <command> [options]

  bank      build + validate the 3,000-question bank (writes restricted/bank.json)
  generate  full pipeline: bank -> 1,500 papers -> fairness -> independent validation -> M1 gate -> exports
  validate  re-validate previously exported artifacts (exit 1 on any mandatory failure)
  status    show which M1 integration modules are present in this checkout
Never prints question text or answers.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import DATA_DIR, DEFAULT_EXAM_ID, DEFAULT_SEED


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m backend.paper_engine.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("bank", "generate", "validate"):
        p = sub.add_parser(name)
        p.add_argument("--exam", default=DEFAULT_EXAM_ID)
        p.add_argument("--seed", type=int, default=DEFAULT_SEED)
        p.add_argument("--out", type=Path, default=None)
        if name == "generate":
            p.add_argument("--papers", type=int, default=1500)
            p.add_argument("--no-distributed", action="store_true")
    sub.add_parser("status")
    a = ap.parse_args(argv)

    if a.cmd == "status":
        from .integration import m1_status
        print(json.dumps(m1_status(), indent=2))
        return 0
    out = a.out or DATA_DIR / a.exam
    if a.cmd == "bank":
        from .question_bank import build_bank, save_bank, validate_bank
        bank = build_bank(a.seed)
        errs = validate_bank(bank)
        save_bank(bank, out / "restricted" / "bank.json")
        print(json.dumps({"questions": len(bank), "errors": errs, "path": str(out / "restricted" / "bank.json")}))
        return 1 if errs else 0
    if a.cmd == "generate":
        from .exporter import run_pipeline
        res = run_pipeline(a.exam, a.seed, a.papers, out, write_distributed=not a.no_distributed)
        print(json.dumps(res, indent=2, default=str))
        return 0 if res["validation_passed"] and res["fairness_passed"] and not res["bank_errors"] else 1
    if a.cmd == "validate":
        from backend.schemas.models import FairnessReport, Paper
        from .question_bank import load_bank
        from .validator import validate_all
        r = out / "restricted"
        bank = load_bank(r / "bank.json")
        papers = [Paper.model_validate(x) for x in json.loads((r / "papers.json").read_text(encoding="utf-8"))]
        report = FairnessReport.model_validate_json((out / "reports" / "fairness_report.json").read_text(encoding="utf-8"))
        groups = [g["paper_ids"] for g in json.loads((out / "reports" / "candidate_groups.json").read_text(encoding="utf-8"))["groups"]]
        index = json.loads((r / "forensic_index.json").read_text(encoding="utf-8"))["question_to_papers"]
        dist_path = r / "distributed_papers.jsonl"
        dist = [json.loads(l) for l in dist_path.read_text(encoding="utf-8").splitlines()] if dist_path.exists() else None
        res = validate_all(bank, papers, report, groups, index, dist, expected_papers=len(papers),
                           expected_groups=len(papers) // 3)
        print(json.dumps({"passed": res["passed"], "failed": [c["check"] for c in res["checks"] if not c["passed"]],
                          "num_checks": len(res["checks"]), "spreads": res["spreads"]}, indent=2))
        return 0 if res["passed"] else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
