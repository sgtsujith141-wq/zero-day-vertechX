"""Held-out synthetic benchmark tests including 3,000-question / 1,500-paper scale."""

from __future__ import annotations

from backend.leak_intelligence.benchmark import run_benchmark
from backend.leak_intelligence.simulator import generate_synthetic_world


def test_held_out_benchmark_full_scale_3000q_1500p() -> None:
    world = generate_synthetic_world(num_questions=3000, num_centres=500, seed=42)
    rep = run_benchmark(world=world, eval_seed=2026)

    assert rep.num_questions == 3000
    assert rep.num_papers == 1500
    assert rep.match_precision >= 0.90
    assert rep.match_recall >= 0.90
    assert rep.source_top1_accuracy >= 0.85
    assert rep.source_top3_accuracy >= 0.95
    assert rep.mixed_set_recall >= 0.65
    assert rep.setter_accuracy == 1.0
    assert rep.fabricated_rejection_rate == 1.0
    assert rep.false_positive_attribution_rate == 0.0
