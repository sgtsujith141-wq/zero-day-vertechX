"""Tests for source attribution: setter-memory (R22), mixed <=3 papers (R23), uncertainty (R24)."""

from __future__ import annotations

from backend.core.interfaces import ForensicInvestigator
from backend.leak_intelligence import make_investigator
from backend.leak_intelligence.simulator import generate_synthetic_case, generate_synthetic_world
from backend.schemas.models import LeakSourceClass, ScoreKind


def test_protocol_conformance() -> None:
    inv = make_investigator()
    assert isinstance(inv, ForensicInvestigator)


def test_r22_setter_memory_leak() -> None:
    world = generate_synthetic_world(num_questions=1000, num_centres=15, seed=31)
    case = generate_synthetic_case(world, "setter_memory_leak", leak_id="LK-SET", seed=401)
    inv = make_investigator()
    report, bundle = inv.investigate_detailed(
        case.submission, world.bank, world.papers, world.assignments
    )
    assert report.source_class == LeakSourceClass.SETTER_MEMORY
    assert report.setter_attributions
    assert report.setter_attributions[0].setter_id == "S01"
    assert any(item.startswith("setter:S01:") for item in bundle.competing_explanations)
    assert any(item.startswith("mixed:") for item in bundle.competing_explanations)


def test_r23_single_paper_leak_has_one_ranked_source() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=321)
    case = generate_synthetic_case(world, "clean_single_paper", leak_id="LK-SINGLE", seed=422)
    report = make_investigator().investigate(
        case.submission, world.bank, world.papers, world.assignments
    )
    assert report.source_class == LeakSourceClass.SINGLE_PAPER
    expected_source = case.ground_truth.source_paper_ids[0]
    assert report.paper_attributions[0].paper_id == expected_source
    assert report.score_kind == ScoreKind.HEURISTIC_SCORE
    assert sum(
        attribution.heuristic_score.value
        for attribution in report.paper_attributions
        if attribution.paper_id != expected_source
    ) == 0.0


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
    report, bundle = inv.investigate_detailed(
        case.submission, world.bank, world.papers, world.assignments
    )
    assert report.paper_attributions[0].paper_id == case.ground_truth.source_paper_ids[0]
    # schema v1.2.0 (D046): uncalibrated heuristic scores only -- no probability, no credible interval
    assert report.score_kind == ScoreKind.HEURISTIC_SCORE
    for pa in [*report.paper_attributions, *report.setter_attributions]:
        assert pa.score_kind == ScoreKind.HEURISTIC_SCORE and pa.calibrated_posterior is None
        assert pa.heuristic_score.calibration_status == "uncalibrated" and pa.heuristic_score.method
        assert 0.0 <= pa.heuristic_score.value <= 1.0
        dumped = pa.model_dump(mode="json")
        assert "posterior" not in dumped and "credible_interval" not in dumped
    assert bundle.score_kind == "heuristic_score" and bundle.calibration_status == "uncalibrated"
    assert "unknown_posterior" not in bundle.to_dict() and "fabricated_posterior" not in bundle.to_dict()
    assert 0.0 <= bundle.unknown_source_heuristic_score <= 1.0
    assert any("not probabilities" in lim for lim in report.limitations)
    assert any("Forged/conflicting" in c or "Weak/conflicting" in c for c in bundle.conflicting_evidence)


def test_reordered_leak_still_attributed() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=34)
    case = generate_synthetic_case(world, "reordered_leak", leak_id="LK-SHUF", seed=404)
    inv = make_investigator()
    report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    assert report.paper_attributions[0].paper_id == case.ground_truth.source_paper_ids[0]
