"""Tests for source attribution: setter-memory (R22), mixed <=3 papers (R23), uncertainty (R24)."""

from __future__ import annotations

from backend.core.interfaces import ForensicInvestigator
from backend.leak_intelligence import make_investigator
from backend.leak_intelligence.simulator import generate_synthetic_case, generate_synthetic_world
from backend.schemas.models import LeakSourceClass


def test_protocol_conformance() -> None:
    inv = make_investigator()
    assert isinstance(inv, ForensicInvestigator)


def test_r22_setter_memory_leak() -> None:
    world = generate_synthetic_world(num_questions=1000, num_centres=15, seed=31)
    case = generate_synthetic_case(world, "setter_memory_leak", leak_id="LK-SET", seed=401)
    inv = make_investigator()
    report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    assert report.source_class == LeakSourceClass.SETTER_MEMORY
    assert report.setter_attributions
    assert report.setter_attributions[0].setter_id == "S01"


def test_r23_mixed_two_and_three_papers() -> None:
    world = generate_synthetic_world(num_questions=1200, num_centres=15, seed=32)
    inv = make_investigator()

    for scenario in ("mixed_two_papers", "mixed_three_papers"):
        case = generate_synthetic_case(world, scenario, leak_id=f"LK-{scenario[:6]}", seed=402)
        report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
        assert report.source_class == LeakSourceClass.MIXED_PAPERS
        pred = {p.paper_id for p in report.paper_attributions}
        gt = set(case.ground_truth.source_paper_ids)
        assert len(pred) <= 3
        assert gt <= pred or len(pred & gt) >= 2


def test_r24_uncertainty_and_forged_paper_id_conflict() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=33)
    case = generate_synthetic_case(world, "forged_paper_id_leak", leak_id="LK-FORGE", seed=403)
    inv = make_investigator()
    report, bundle = inv.investigate_with_evidence(
        case.submission, world.bank, world.papers, world.assignments
    )
    assert report.paper_attributions[0].paper_id == case.ground_truth.source_paper_ids[0]
    for pa in report.paper_attributions:
        lo, hi = pa.credible_interval
        assert 0.0 <= lo <= pa.posterior <= hi <= 1.0
    assert any("Forged/conflicting" in c or "Weak/conflicting" in c for c in bundle.conflicting_evidence)


def test_reordered_leak_still_attributed() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=34)
    case = generate_synthetic_case(world, "reordered_leak", leak_id="LK-SHUF", seed=404)
    inv = make_investigator()
    report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    assert report.paper_attributions[0].paper_id == case.ground_truth.source_paper_ids[0]
