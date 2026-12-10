"""GhostForge (Member 2): question bank, Rasch fairness, CP-SAT paper generation.

Factories required by docs/INTEGRATION.md:
    from backend.paper_engine import make_paper_generator, make_fairness_verifier
"""

from __future__ import annotations

from backend.core.interfaces import FairnessVerifier, PaperGenerator

from .fairness import RaschFairnessVerifier
from .generator import CpSatPaperGenerator
from .question_bank import build_bank


def make_paper_generator() -> PaperGenerator:
    return CpSatPaperGenerator()


def make_fairness_verifier() -> FairnessVerifier:
    return RaschFairnessVerifier()


__all__ = ["CpSatPaperGenerator", "RaschFairnessVerifier", "build_bank", "make_fairness_verifier", "make_paper_generator"]
