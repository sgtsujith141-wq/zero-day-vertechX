"""Explicit statistical uncertainty, posterior, and credible-interval model.

Model specification (documented per GhostTrace security & statistical rules):
- Hypotheses:
  1. Single-paper source H_single(P): leaked items originate from one paper P.
  2. Mixed-paper source H_mixed(S), |S| in {2, 3}: items originate from <=3 papers.
  3. Setter-memory source H_setter(s): items originate from setter s's portfolio
     rather than a single exam paper (authorship != proof of disclosure).
  4. Fabricated / decoy H_fab: items are fabricated or unrelated to the bank.
  5. Unknown / other-source H_unknown: catch-all baseline preventing forced
     attribution when evidence is weak or ambiguous.
- Priors:
  - Complexity penalty per extra paper in H_mixed: -lambda_k * (|S| - 1).
  - Unknown baseline prior scales with unmatched/ambiguous evidence.
- Dependence dampening:
  - Overlapping papers and correlated items violate strict independence.
  - A temperature/dampening factor tau in (0, 1] scales log-likelihoods to avoid
    overconfident posteriors.
- Credible intervals:
  - Beta-approximated 90% credible interval around posterior p with effective
    evidence n_eff, clamped so 0 <= lo <= posterior <= hi <= 1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class StatisticalModelConfig:
    temperature: float = 0.55  # dependence dampening (<1 prevents overconfidence)
    complexity_penalty_per_paper: float = 3.2
    unknown_baseline_log_prior: float = -1.5
    fabricated_log_prior: float = -1.0
    credible_z: float = 1.645  # ~90% credible interval


def softmax_log_scores(log_scores: dict[str, float], temperature: float = 1.0) -> dict[str, float]:
    """Numerically stable softmax over log-scores."""
    if not log_scores:
        return {}
    scaled = {k: v * temperature for k, v in log_scores.items()}
    max_v = max(scaled.values())
    exps = {k: math.exp(max(-50.0, min(50.0, v - max_v))) for k, v in scaled.items()}
    total = sum(exps.values())
    if total <= 0.0:
        uniform = 1.0 / len(log_scores)
        return {k: uniform for k in log_scores}
    return {k: v / total for k, v in exps.items()}


def posterior_credible_interval(
    posterior: float,
    effective_evidence: float,
    *,
    z: float = 1.645,
) -> tuple[float, float]:
    """Compute a bounded Beta-Binomial normal-approx credible interval containing posterior."""
    p = max(0.0, min(1.0, posterior))
    n_eff = max(2.0, effective_evidence)
    # Beta(alpha, beta) with pseudo-count prior 2.0
    se = math.sqrt((p * (1.0 - p) + 0.25 / n_eff) / (n_eff + 2.0))
    lo = max(0.0, p - z * se)
    hi = min(1.0, p + z * se)
    # Guarantee exact contract invariant 0 <= lo <= p <= hi <= 1
    lo = min(lo, p)
    hi = max(hi, p)
    return (round(lo, 6), round(hi, 6))


def compute_ece_and_brier(predictions: list[tuple[float, int]], num_bins: int = 5) -> tuple[float, float]:
    """Compute Expected Calibration Error (ECE) and Brier score on (prob, outcome in {0,1})."""
    if not predictions:
        return 0.0, 0.0
    brier = sum((p - y) ** 2 for p, y in predictions) / len(predictions)
    ece = 0.0
    n = len(predictions)
    for b in range(num_bins):
        lo = b / num_bins
        hi = (b + 1) / num_bins
        bucket = [
            (p, y)
            for p, y in predictions
            if (lo <= p < hi) or (b == num_bins - 1 and p == 1.0)
        ]
        if not bucket:
            continue
        avg_p = sum(p for p, _ in bucket) / len(bucket)
        avg_y = sum(y for _, y in bucket) / len(bucket)
        ece += (len(bucket) / n) * abs(avg_p - avg_y)
    return round(ece, 6), round(brier, 6)
