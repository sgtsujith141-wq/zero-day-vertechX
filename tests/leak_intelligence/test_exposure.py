"""Tests for exposure analysis and non-mutation of assignments."""

from __future__ import annotations

from backend.leak_intelligence import make_investigator
from backend.leak_intelligence.simulator import generate_synthetic_case, generate_synthetic_world


def test_exposure_analysis_counts_and_non_mutation() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=51)
    assignments_before = [a.model_dump() for a in world.assignments]
    case = generate_synthetic_case(world, "partial_leak", leak_id="LK-EXP", seed=501)

    inv = make_investigator()
    _, bundle = inv.investigate_with_evidence(
        case.submission, world.bank, world.papers, world.assignments
    )
    exp = bundle.exposure
    assert exp["unique_leaked_questions"] == 35
    assert exp["matched_original_questions"] == 35
    assert exp["dissemination_proven"] is False
    assert len(exp["exposed_selected_papers"]) >= 1
    assert len(exp["affected_centres"]) >= 1
    top_centre = exp["affected_centres"][0]
    assert 0.0 < top_centre["exposed_selected_proportion"] <= 1.0
    assert [a.model_dump() for a in world.assignments] == assignments_before
