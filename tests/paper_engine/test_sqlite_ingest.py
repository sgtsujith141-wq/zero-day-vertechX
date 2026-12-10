"""Isolated SQLite ingestion through M1's GhostPaperSystem.ingest (never direct SQL inserts).

PENDING until M1's backend/core/system.py (commit 68bd00c) is merged into this branch.
The body must be completed against M1's actual constructor / exam-creation API once
available (see docs/paper_engine/handoff.md §SQLite); it is not guessed here.
"""

import pytest

from backend.paper_engine.integration import m1_status


def test_isolated_sqlite_ingestion_3000_1500_1():
    if not m1_status()["backend.core.system.GhostPaperSystem"]:
        pytest.skip("PENDING: backend.core.system.GhostPaperSystem not in checkout (M1 68bd00c not merged)")
    pytest.skip("PENDING: finalise against M1's GhostPaperSystem constructor and DRAFT-exam API after merge")
