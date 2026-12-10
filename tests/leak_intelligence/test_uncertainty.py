"""Tests for statistical uncertainty, credible intervals, calibration, and insufficient evidence."""

from __future__ import annotations

from backend.leak_intelligence import make_investigator
from backend.leak_intelligence.simulator import generate_synthetic_case, generate_synthetic_world
from backend.leak_intelligence.uncertainty import compute_ece_and_brier, posterior_credible_interval
from backend.schemas.models import LeakSourceClass, LeakSubmission


def test_credible_interval_bounds_and_calibration() -> None:
    for p in (0.0, 0.15, 0.5, 0.85, 1.0):
        lo, hi = posterior_credible_interval(p, 20.0)
        assert 0.0 <= lo <= p <= hi <= 1.0
    ece, brier = compute_ece_and_brier([(0.9, 1), (0.1, 0), (0.8, 1), (0.2, 0)])
    assert 0.0 <= ece <= 0.2
    assert 0.0 <= brier <= 0.05


def test_insufficient_evidence_does_not_force_high_confidence_attribution() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=41)
    # 18 decoys + only 2 real items -> insufficient for confident attribution
    items = [world.bank[0].content.stem, world.bank[1].content.stem] + [
        f"Fabricated unrelated item {i} about ancient pottery" for i in range(18)
    ]
    sub = LeakSubmission(
        leak_id="LK-INSUFF",
        exam_id=world.exam_id,
        received_at="2026-12-10T12:00:00Z",
        items=items,
    )
    inv = make_investigator()
    report = inv.investigate(sub, world.bank, world.papers, world.assignments)
    assert report.source_class in (LeakSourceClass.INCONCLUSIVE, LeakSourceClass.FABRICATED)
    assert report.overall_confidence < 0.6


def test_ambiguous_overlapping_papers_reports_uncertainty() -> None:
    world = generate_synthetic_world(num_questions=300, num_centres=10, seed=42)
    case = generate_synthetic_case(world, "ambiguous_overlapping_papers", leak_id="LK-AMB", seed=405)
    inv = make_investigator()
    report, bundle = inv.investigate_with_evidence(
        case.submission, world.bank, world.papers, world.assignments
    )
    assert len(bundle.competing_explanations) >= 2
    assert any("Release records" in lim for lim in report.limitations)
