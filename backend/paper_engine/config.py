"""GhostForge configuration. Exam constants come from backend.schemas.common (single source of truth)."""

from __future__ import annotations

from pathlib import Path

from backend.schemas.common import (  # noqa: F401  (re-exported for convenience)
    ABILITY_LEVELS,
    CANDIDATES_PER_CENTRE,
    MAX_EXPECTED_SCORE_SPREAD,
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
    NUM_CANDIDATE_PAPERS,
    NUM_CENTRES,
    NUM_QUESTIONS,
    NUM_SETTERS,
    NUM_TOPICS,
    QUESTIONS_PER_PAPER,
    QUESTIONS_PER_SETTER,
    QUESTIONS_PER_TOPIC_PER_PAPER,
)

GENERATOR_VERSION = "ghostforge-1.0.0"
DEFAULT_EXAM_ID = "EX-DEMO2026"
DEFAULT_SEED = 2026

TOPICS: dict[str, str] = {
    "T01": "Programming Fundamentals",
    "T02": "Data Structures",
    "T03": "Algorithms",
    "T04": "Operating Systems",
    "T05": "Database Management Systems",
    "T06": "Computer Networks",
    "T07": "Cybersecurity",
    "T08": "Computer Architecture",
    "T09": "Software Engineering",
    "T10": "Discrete Mathematics and Logic",
}
QUESTIONS_PER_TOPIC = NUM_QUESTIONS // NUM_TOPICS  # 300
SETTERS_PER_TOPIC = NUM_SETTERS // NUM_TOPICS  # 4 topic-specialist setters per topic

# Nine difficulty strata (logits). Questions are ranked by template complexity within
# their topic and mapped to strata; b = centre + small deterministic jitter.
STRATA_CENTRES = (-2.0, -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0)
DIFFICULTY_JITTER = 0.1

# CP-SAT fairness band: every candidate paper's E(theta) lies within
# [target - HALF_BAND, target + HALF_BAND] at every ability level, so ANY subset of
# candidates (in particular any one-per-centre selection) has spread <= 2*HALF_BAND < 0.5.
FAIRNESS_HALF_BAND = 0.2
PROB_SCALE = 100_000  # integer scaling of probabilities for CP-SAT
CANDIDATES_PER_CELL = 6  # bounded CP-SAT model: least-exposed candidates per (topic, stratum) cell

DATA_DIR = Path("data") / "ghostforge"  # data/ is gitignored
