"""GhostTrace — Leak Intelligence & Forensic Attribution (Member 3)."""

from .investigator import GhostTraceInvestigator


def make_investigator() -> GhostTraceInvestigator:
    """Zero-argument factory required by docs/INTEGRATION.md."""
    return GhostTraceInvestigator()


__all__ = ["GhostTraceInvestigator", "make_investigator"]
