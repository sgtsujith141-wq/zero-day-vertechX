"""Requirement traceability. Pending/partial requirements are SKIPPED, never passed."""

from pathlib import Path

import pytest

from tests import render_matrix
from tests.requirements_matrix import REQUIREMENTS

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("rid", sorted(REQUIREMENTS))
def test_requirement(rid: str) -> None:
    req = REQUIREMENTS[rid]
    assert req["status"] in {"pending", "partial", "implemented"}
    if req["status"] != "implemented":
        pytest.skip(f"{req['status'].upper()} {rid} ({req['owner']}): {req['text']} -> {req['test']}")
    assert (ROOT / req["test"]).exists(), f"{rid} marked implemented but {req['test']} is missing"
    assert req["evidence"], f"{rid} implemented without evidence"


def test_matrix_in_sync_with_docs() -> None:
    assert render_matrix.main(["--check"]) == 0, "run: python -m tests.render_matrix"
