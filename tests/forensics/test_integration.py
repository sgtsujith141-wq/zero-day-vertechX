"""M3 integration seams: factory discovery, adapter modes, context surface."""

import pytest

from backend.forensics.integration import (
    ForensicAccessDenied,
    GhostTraceAdapter,
    IntegrationPending,
    build_forensic_context,
    load_ghostbrain,
    load_investigator,
)
from backend.forensics.vault import Actor
from tests.harness import EXAM, build, to_state


def test_factory_unavailable_is_reported_not_fabricated(monkeypatch):
    """Controlled substitution: behaves the same whether or not M3's package is installed."""
    import backend.forensics.integration as integ
    monkeypatch.setattr(integ, "_factory", lambda name: None)
    assert load_investigator() is None
    with pytest.raises(IntegrationPending):
        GhostTraceAdapter(None, None)


def test_factory_that_violates_the_protocol_is_rejected(monkeypatch):
    import backend.forensics.integration as integ
    monkeypatch.setattr(integ, "_factory", lambda name: (lambda: object()))
    with pytest.raises(TypeError, match="ForensicInvestigator"):
        load_investigator()


def test_real_factory_when_present():
    """Runs only when M3's make_investigator() is actually merged; otherwise SKIPPED (not passed)."""
    import importlib
    mod = importlib.import_module("backend.leak_intelligence")
    if not hasattr(mod, "make_investigator"):
        pytest.skip("M3 GhostTrace (backend.leak_intelligence.make_investigator) not merged in this checkout")
    from backend.core.interfaces import ForensicInvestigator
    assert isinstance(load_investigator(), ForensicInvestigator)


def test_context_surface_and_inputs(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    ctx = build_forensic_context(env.system)
    assert load_ghostbrain(ctx) is None
    assert not hasattr(ctx, "system")  # no public handle to mutating system methods
    with pytest.raises(ForensicAccessDenied):
        ctx.forensic_inputs(EXAM, Actor("investigator", "i"))
    with pytest.raises(Exception):
        ctx.forensic_inputs(EXAM, Actor("ghostbrain", "svc"))
    env.after_T()
    env.system.release_online(EXAM, "C001")
    inp = ctx.forensic_inputs(EXAM, Actor("investigator", "i"))
    assert inp.access_basis == "post_release" and len(inp.bank) == 3000 and len(inp.papers) == 18
    assert len(inp.assignments) == 6 and len(inp.setter_portfolios) == 40
    assert all(len(v) == 90 for v in inp.paper_membership.values())
    assert inp.release_evidence.counts["token_issued"] == 1 and inp.audit.snapshot_sha256


def test_adapter_prefers_evidence_aware_method(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.system.release_online(EXAM, "C001")
    ctx = build_forensic_context(env.system)
    seen = {}

    class EvidenceAware:
        def investigate(self, *a):
            raise AssertionError("legacy path should not be used")

        def investigate_with_evidence(self, leak, inputs):
            seen["confirmed"] = inputs.release_evidence.counts["decryption_confirmed"]
            from backend.schemas.models import LeakReport
            return LeakReport(report_id="R", leak_id=leak.leak_id, exam_id=leak.exam_id,
                              generated_at="2027-03-01T10:00:00Z", num_items=20,
                              item_matches=[{"item_index": i, "match_type": "decoy", "similarity": 0.1}
                                            for i in range(20)], estimated_decoy_fraction=1.0,
                              source_class="fabricated", paper_attributions=[], overall_confidence=0.2,
                              method="stub", evidence_sha256="1" * 64)
    from backend.schemas.models import LeakSubmission
    leak = LeakSubmission(leak_id="L2", exam_id=EXAM, received_at="2027-03-01T10:00:00Z", items=["x"] * 20)
    out = GhostTraceAdapter(EvidenceAware(), ctx).investigate(EXAM, leak, Actor("investigator", "i"))
    assert out["adapter_mode"] == "investigate_with_evidence" and seen["confirmed"] == 0
    assert "not findings of guilt" in out["interpretation"]
