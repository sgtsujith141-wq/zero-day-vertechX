"""Rasch model: P(correct | theta, b) = 1 / (1 + exp(-(theta - b))); E(theta) = sum over items."""

from __future__ import annotations

from typing import Sequence

import numpy as np

from .config import ABILITY_LEVELS


def p_correct(theta: float, b: np.ndarray | float) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-(theta - np.asarray(b, dtype=np.float64))))


def expected_score(theta: float, difficulties: Sequence[float]) -> float:
    return float(p_correct(theta, np.asarray(difficulties, dtype=np.float64)).sum())


def expected_scores_matrix(index: np.ndarray, b: np.ndarray, abilities: Sequence[float] = ABILITY_LEVELS) -> np.ndarray:
    """index: (num_papers, 90) integer indices into b. Returns (len(abilities), num_papers) float64."""
    return np.stack([p_correct(t, b)[index].sum(axis=1) for t in abilities])
