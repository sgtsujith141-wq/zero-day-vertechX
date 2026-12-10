"""Requirement traceability. Pending requirements are SKIPPED, never passed."""

import re
from pathlib import Path

import pytest

from tests.requirements_matrix import REQUIREMENTS

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("rid", sorted(REQUIREMENTS))
def test_requirement(rid: str) -> None:
    req = REQUIREMENTS[rid]
    if req["status"] == "pending":
        pytest.skip(f"PENDING {rid} ({req['owner']}): {req['text']} -> {req['test']}")
    assert (ROOT / req["test"]).exists(), f"{rid} marked implemented but {req['test']} is missing"


def test_matrix_in_sync_with_docs() -> None:
    doc = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"^\|\s*(R\d{2})\s*\|", doc, flags=re.M))
    assert documented == set(REQUIREMENTS), "docs/TESTING.md matrix and tests/requirements_matrix.py differ"
