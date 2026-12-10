"""Adapters to Member 1's code. Nothing here re-implements M1 logic; if M1 modules are not
present in the checkout, callers get M1Unavailable (never a fabricated success).

M1 API (verified against merged commit 68bd00c):
  backend.integrity.paper_gate.validate_papers(papers, bank, report, *, exam_id, expected_count)
  backend.core.system.GhostPaperSystem.ingest(exam_id, bank, papers, report, *, expected_papers) -> dict
  backend.integrity.synthetic.paper_sha256(question_ids) -> str
"""

from __future__ import annotations

import importlib
from typing import Any, Mapping, Sequence

from backend.schemas.models import FairnessReport, Paper, Question

from .analytics import overlap_stats


class M1Unavailable(RuntimeError):
    pass


def m1_status() -> dict[str, bool]:
    out = {}
    for mod, attr in [("backend.integrity.paper_gate", "validate_papers"), ("backend.core.system", "GhostPaperSystem"),
                      ("backend.integrity.synthetic", "paper_sha256"), ("backend.core.database", "connect")]:
        try:
            out[f"{mod}.{attr}"] = hasattr(importlib.import_module(mod), attr)
        except ImportError:
            out[f"{mod}.{attr}"] = False
    return out


def _require(mod: str, attr: str) -> Any:
    try:
        return getattr(importlib.import_module(mod), attr)
    except (ImportError, AttributeError) as e:
        raise M1Unavailable(f"{mod}.{attr} not available in this checkout (merge M1 68bd00c)") from e


def run_m1_gate(papers: Sequence[Paper], bank: Sequence[Question], report: FairnessReport, exam_id: str,
                expected_count: int = 1500) -> Any:
    validate_papers = _require("backend.integrity.paper_gate", "validate_papers")
    return validate_papers(list(papers), list(bank), report, exam_id=exam_id, expected_count=expected_count)


def ingest(system: Any, exam_id: str, bank: Sequence[Question], papers: Sequence[Paper], report: FairnessReport,
           candidate_groups: Sequence[Sequence[str]] | None = None) -> dict:
    """Persist through M1's GhostPaperSystem.ingest (gate + SQLite + audit). Never writes SQL directly.
    candidate_groups (M1 D036): GhostForge's overlap-minimised triples; M1 keeps each triple at one centre."""
    groups = [list(g) for g in candidate_groups] if candidate_groups is not None else None
    return system.ingest(exam_id, list(bank), list(papers), report, expected_papers=len(papers),
                         candidate_groups=groups)


def ingest_request(exam_id: str, bank: Sequence[Question], papers: Sequence[Paper], report: FairnessReport,
                   candidate_groups: Sequence[Sequence[str]] | None = None) -> dict:
    """JSON body for POST /api/v1/exams/{exam_id}/papers:ingest (M1 `IngestIn`: bank, papers, fairness_report, optional candidate_groups;
    requires the `admin` role). exam_id travels in the URL, not the body."""
    return {
        "bank": [q.model_dump(mode="json") for q in bank],
        "papers": [p.model_dump(mode="json") for p in papers],
        "fairness_report": report.model_dump(mode="json"),
        **({"candidate_groups": [list(g) for g in candidate_groups]} if candidate_groups is not None else {}),
    }


def allocation_overlap(allocations: Mapping[str, Sequence[str]], papers: Sequence[Paper]) -> dict:
    """Measure ACTUAL within-centre and cross-centre overlap from M1 allocation records
    ({centre_id: [3 candidate paper ids]}). Distinct from GhostForge's proposed groups."""
    groups = [list(v) for v in allocations.values()]
    st = overlap_stats(papers, groups)
    return {"within_centre": st.get("within_group"), "cross_centre": st.get("cross_group"), "all_pairs": st["all_pairs"]}
