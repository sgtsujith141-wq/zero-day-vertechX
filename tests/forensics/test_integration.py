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
from backend.schemas.models import LeakSubmission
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
                              method="stub", evidence_sha256="1" * 64, score_kind="heuristic_score")
    from backend.schemas.models import LeakSubmission
    leak = LeakSubmission(leak_id="L2", exam_id=EXAM, received_at="2027-03-01T10:00:00Z", items=["x"] * 20)
    out = GhostTraceAdapter(EvidenceAware(), ctx).investigate(EXAM, leak, Actor("investigator", "i"))
    assert out["adapter_signature"] == "investigate_with_evidence(leak, inputs)" and seen["confirmed"] == 0
    assert "not findings of guilt" in out["interpretation"]


def test_ghostbrain_loader_unavailable(tmp_path, monkeypatch):
    import backend.forensics.integration as integ
    monkeypatch.setattr(integ, "_factory", lambda name: None)
    ctx = build_forensic_context(build(tmp_path, 2, 0).system)
    assert load_ghostbrain(ctx) is None


def test_ghostbrain_loader_refuses_synthetic_defaults(tmp_path, monkeypatch):
    import backend.forensics.integration as integ
    from backend.forensics.integration import IntegrationPending
    ctx = build_forensic_context(build(tmp_path, 2, 0).system)
    monkeypatch.setattr(integ, "_factory", lambda name: (lambda: object()))
    with pytest.raises(IntegrationPending):
        load_ghostbrain(ctx)


def test_real_ghostbrain_binds_to_m1_context_and_routes_stay_unavailable(tmp_path):
    """M3 a9dd666: make_ghostbrain(context=...) returns the context-bound production service (no synthetic
    data, no local store). HTTP routes stay 501 until M1 wires authenticated GhostBrain routes."""
    import importlib
    mod = importlib.import_module("backend.leak_intelligence.brain.orchestrator")
    if not hasattr(mod, "make_ghostbrain"):
        pytest.skip("M3 GhostBrain not merged")
    ctx = build_forensic_context(to_state(build(tmp_path, 2, 0), "DISTRIBUTED").system)
    brain = load_ghostbrain(ctx)
    assert type(brain).__name__ == "ProductionGhostBrainService"
    with pytest.raises(Exception):  # synthetic or local storage is refused alongside a production context
        mod.make_ghostbrain(context=ctx, synthetic_mode=True)


def test_gated_provider_denies_ghostbrain_content(tmp_path):
    """M1's ExamDataProvider for GhostBrain reads only via the release gate; GhostBrain role has no content."""
    from backend.forensics.integration import GatedExamDataProvider
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.system.release_online(EXAM, "C001")
    with pytest.raises(Exception):
        GatedExamDataProvider(build_forensic_context(env.system)).get_exam_data(EXAM)


def _report(report_id, leak, paper_attributions):
    from backend.schemas.models import LeakItemMatch, LeakItemMatchType, LeakSourceClass, LeakReport
    return LeakReport(report_id=report_id, leak_id=leak.leak_id, exam_id=leak.exam_id,
                      generated_at="2027-03-01T10:00:00Z", num_items=len(leak.items),
                      item_matches=[LeakItemMatch(item_index=i, match_type=LeakItemMatchType.UNMATCHED, similarity=0.0)
                                    for i in range(len(leak.items))],
                      estimated_decoy_fraction=0.0, source_class=LeakSourceClass.INCONCLUSIVE,
                      paper_attributions=paper_attributions, setter_attributions=[], overall_confidence=0.0,
                      method="test", limitations=[], evidence_sha256="0" * 64, score_kind="heuristic_score")


def _released(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.system.release_online(EXAM, "C001")
    return env


@pytest.mark.parametrize("field", ["paper", "centre", "bundle_exam"])
def test_out_of_scope_report_or_bundle_rejected_and_not_stored(tmp_path, field):
    """Item 3: every identifier in an M3 report must belong to the authorised exam."""
    from backend.schemas.models import PaperAttribution
    env = _released(tmp_path)
    ctx = build_forensic_context(env.system)

    class Bundle:
        def __init__(self, exam):
            self.exam_id, self.leak_id, self.report_id = exam, "L1", "R1"

        def to_dict(self):
            return {"exam_id": self.exam_id, "detailed_matches": []}

    class Rogue:
        def investigate(self, leak, bank, papers, assignments):
            raise AssertionError("must prefer investigate_forensic_details")

        def investigate_forensic_details(self, leak, inputs):
            pid = inputs.papers[0].paper_id if field != "paper" else "P9999"
            cid = inputs.assignments[0].centre_id if field != "centre" else "C999"
            rep = _report("R1", leak, [PaperAttribution(paper_id=pid, centre_ids=[cid], matched_question_count=0,
                                                         unique_evidence_count=0, score_kind="heuristic_score",
                                                         heuristic_score={"value": 0.1, "method": "test"})])
            return rep, Bundle("EX-OTHER" if field == "bundle_exam" else EXAM)

    leak = LeakSubmission(leak_id="L1", exam_id=EXAM, received_at="2027-03-01T10:00:00Z", items=["x"] * 20)
    before = len(ctx.vault.list(EXAM, Actor("investigator", "i")))
    with pytest.raises(TypeError):
        GhostTraceAdapter(Rogue(), ctx).investigate(EXAM, leak, Actor("investigator", "i"))
    after = ctx.vault.list(EXAM, Actor("investigator", "i"))
    assert len(after) == before + 1  # only the submission; no bundle stored for a rejected report
    assert all(r.original_name != "ghosttrace_evidence_bundle.json" for r in after)


def test_shared_protocol_only_investigator_still_supported(tmp_path):
    """Item 2: an investigator implementing only ForensicInvestigator.investigate keeps working."""
    env = _released(tmp_path)
    ctx = build_forensic_context(env.system)

    class Plain:
        def investigate(self, leak, bank, papers, assignments):
            return _report("R2", leak, [])

    leak = LeakSubmission(leak_id="L2", exam_id=EXAM, received_at="2027-03-01T10:00:00Z", items=["x"] * 20)
    out = GhostTraceAdapter(Plain(), ctx).investigate(EXAM, leak, Actor("investigator", "i"))
    assert out["adapter_mode"] == "investigate" and out["evidence_bundle_id"] is None

