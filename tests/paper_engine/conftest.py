import pytest

from backend.paper_engine.fairness import RaschFairnessVerifier
from backend.paper_engine.generator import CpSatPaperGenerator
from backend.paper_engine.question_bank import build_bank

SEED = 2026
EXAM = "EX-DEMO2026"


@pytest.fixture(scope="session")
def bank():
    return build_bank(SEED)


@pytest.fixture(scope="session")
def small(bank):
    g = CpSatPaperGenerator(exam_id=EXAM)
    return g, g.generate(bank, 30, SEED)


@pytest.fixture(scope="session")
def full(bank):
    """Full-scale run (1,500 papers) — executed once per test session (~3-4 min)."""
    g = CpSatPaperGenerator(exam_id=EXAM)
    papers = g.generate(bank, 1500, SEED)
    report = RaschFairnessVerifier().verify(papers, bank, "FR-test-full")
    return g, papers, report
