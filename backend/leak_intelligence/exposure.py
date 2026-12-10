"""Exposure analysis for potentially affected papers and examination centres.

Distinguishes potential question exposure (a centre's selected or candidate
paper contains matched leaked questions) from proven dissemination. Never claims
every centre sharing a question was compromised, and never mutates assignments.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from backend.schemas.models import CentreAssignment, LeakItemMatchType, Paper, PaperStatus

from .matching import DetailedItemMatch


@dataclass(frozen=True)
class CentreExposure:
    centre_id: str
    selected_paper_id: str
    exposed_selected_count: int
    selected_paper_length: int
    exposed_selected_proportion: float
    candidate_exposed_counts: dict[str, int]
    exposure_status: str  # "potential_selected_exposure" | "candidate_only_exposure"


@dataclass(frozen=True)
class ExposureReport:
    unique_leaked_questions: int
    matched_original_questions: int
    unmatched_or_fabricated_questions: int
    exposed_selected_papers: tuple[str, ...]
    exposed_candidate_papers: tuple[str, ...]
    affected_centres: tuple[CentreExposure, ...]
    dissemination_proven: bool = False
    notes: tuple[str, ...] = (
        "Exposure reflects question overlap with assigned papers only; it does not prove dissemination at a centre.",
    )


def analyze_exposure(
    matches: Sequence[DetailedItemMatch],
    papers: Sequence[Paper],
    assignments: Sequence[CentreAssignment],
) -> ExposureReport:
    """Compute potential paper and centre exposure without mutating assignments."""
    unique_items = [m for m in matches if m.duplicate_of_index is None]
    matched_qids = {
        m.question_id
        for m in unique_items
        if m.match_type in (LeakItemMatchType.EXACT, LeakItemMatchType.EDITED) and m.question_id
    }
    unmatched_count = sum(
        1 for m in unique_items if m.match_type in (LeakItemMatchType.DECOY, LeakItemMatchType.UNMATCHED)
    )

    paper_map = {p.paper_id: p for p in papers}
    paper_overlap: dict[str, int] = {}
    exposed_selected: list[str] = []
    exposed_candidate: list[str] = []

    for p in papers:
        overlap = len(set(p.question_ids) & matched_qids)
        if overlap > 0:
            paper_overlap[p.paper_id] = overlap
            if p.status == PaperStatus.SELECTED:
                exposed_selected.append(p.paper_id)
            else:
                exposed_candidate.append(p.paper_id)

    affected_centres: list[CentreExposure] = []
    for a in assignments:
        sel_overlap = paper_overlap.get(a.selected_paper_id, 0)
        cand_overlaps = {
            pid: paper_overlap[pid]
            for pid in a.candidate_paper_ids
            if paper_overlap.get(pid, 0) > 0
        }
        if sel_overlap == 0 and not cand_overlaps:
            continue
        sel_paper = paper_map.get(a.selected_paper_id)
        sel_len = len(sel_paper.question_ids) if sel_paper else 90
        affected_centres.append(
            CentreExposure(
                centre_id=a.centre_id,
                selected_paper_id=a.selected_paper_id,
                exposed_selected_count=sel_overlap,
                selected_paper_length=sel_len,
                exposed_selected_proportion=round(sel_overlap / max(sel_len, 1), 6),
                candidate_exposed_counts=cand_overlaps,
                exposure_status=(
                    "potential_selected_exposure" if sel_overlap > 0 else "candidate_only_exposure"
                ),
            )
        )

    affected_centres.sort(key=lambda c: (-c.exposed_selected_count, c.centre_id))
    return ExposureReport(
        unique_leaked_questions=len(unique_items),
        matched_original_questions=len(matched_qids),
        unmatched_or_fabricated_questions=unmatched_count,
        exposed_selected_papers=tuple(sorted(exposed_selected)),
        exposed_candidate_papers=tuple(sorted(exposed_candidate)),
        affected_centres=tuple(affected_centres),
    )
