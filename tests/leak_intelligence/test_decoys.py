"""Tests for decoy detection and fabricated leaks (R21)."""

from __future__ import annotations

from backend.leak_intelligence import make_investigator
from backend.leak_intelligence.simulator import generate_synthetic_case, generate_synthetic_world
from backend.schemas.models import LeakItemMatchType, LeakSourceClass


def test_r21_decoys_up_to_20_percent() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=21)
    case = generate_synthetic_case(world, "decoys_20pct", leak_id="LK-DEC", seed=301)
    assert case.ground_truth.measured_decoy_fraction == 0.2

    inv = make_investigator()
    report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    assert 0.15 <= report.estimated_decoy_fraction <= 0.25
    decoys = sum(1 for m in report.item_matches if m.match_type == LeakItemMatchType.DECOY)
    assert decoys == 6
    assert report.paper_attributions[0].paper_id == case.ground_truth.source_paper_ids[0]


def test_entirely_fabricated_leak_rejected() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=22)
    case = generate_synthetic_case(world, "fabricated_leak", leak_id="LK-FAB", seed=302)

    inv = make_investigator()
    report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    assert report.source_class == LeakSourceClass.FABRICATED
    assert report.estimated_decoy_fraction >= 0.9
    assert report.paper_attributions == []
