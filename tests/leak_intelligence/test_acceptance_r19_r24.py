"""R19-R24 acceptance on an INDEPENDENT synthetic world (M2 GhostForge: 3,000 questions, 1,500 papers, 500
centres) with leaks built by tests/leak_intelligence/acceptance.py. Known ground truth; synthetic only.

Thresholds are requirement-level floors fixed in this file. The measured values are printed (-s) and recorded in
docs/GHOSTTRACE_ACCEPTANCE.md from scripts/ghosttrace_acceptance.py. Nothing here claims real-world accuracy or
calibration: every published score is an uncalibrated heuristic_score (D046).
"""

import pytest
from pydantic import ValidationError

from backend.schemas.models import LeakItemMatchType, LeakSourceClass, LeakSubmission, ScoreKind
from tests.leak_intelligence import acceptance as A

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def evaluated():
    w = A.build_world()
    assert len(w.bank) == 3000 and len(w.papers) == 1500 and len(w.assignments) == 500
    outcomes = A.run(w, A.make_cases(w))
    m = A.metrics(outcomes)
    print("\nGhostTrace acceptance metrics:", m)
    return w, outcomes, m


def _of(outcomes, prefix):
    sel = [o for o in outcomes if o.case.name.startswith(prefix)]
    assert sel, prefix
    return sel


def test_r19_boundaries_and_full_range(evaluated):
    _, outcomes, _ = evaluated
    for n in (19, 91):
        with pytest.raises(ValidationError):
            LeakSubmission(leak_id="LK-B", exam_id=A.EXAM, received_at="2027-03-01T10:00:00Z", items=["x"] * n)
    for o in _of(outcomes, "r19_clean_"):
        assert len(o.report.item_matches) == len(o.case.items) in (20, 45, 90)
        assert o.pred_qids == o.case.truth                                   # every item matched correctly
        assert o.source_class == LeakSourceClass.SINGLE_PAPER and o.papers[0] == o.case.source_papers[0]


def test_r20_partial_altered_and_semantic_changes(evaluated):
    _, outcomes, _ = evaluated
    edited = _of(outcomes, "r20_partial_edited")
    fracs = [f for o in edited for f in o.case.edit_fractions]
    assert max(fracs) <= 0.10 and sum(f > 0 for f in fracs) / len(fracs) >= 0.8   # real edits, within 10%
    hits = sum(p == t for o in edited for p, t in zip(o.pred_qids, o.case.truth))
    assert hits / sum(len(o.case.truth) for o in edited) >= 0.95
    assert sum(o.papers[:1] == list(o.case.source_papers) for o in edited) / len(edited) >= 0.9
    sem = _of(outcomes, "r20_semantic_changes")
    for o in sem:
        for k in o.case.semantic_change_items:   # a changed value is never published as the bank question
            assert o.pred_qids[k] is None
            assert o.report.item_matches[k].match_type in (LeakItemMatchType.DECOY, LeakItemMatchType.UNMATCHED)
            assert o.report.item_matches[k].question_id is None
    assert sum(o.papers[:1] == list(o.case.source_papers) for o in sem) / len(sem) >= 0.9


def test_r21_decoys_and_fabricated(evaluated):
    _, outcomes, m = evaluated
    dec = _of(outcomes, "r21_20pct_plausible_decoys")
    for o in dec:
        assert sum(t is None for t in o.case.truth) / len(o.case.truth) == pytest.approx(0.20)
    decoy_items = [(o, i) for o in dec for i, t in enumerate(o.case.truth) if t is None]
    assert sum(o.pred_qids[i] is None for o, i in decoy_items) / len(decoy_items) >= 0.95
    assert sum(o.source_class == LeakSourceClass.SINGLE_PAPER and o.papers[:1] == list(o.case.source_papers)
               for o in dec) / len(dec) >= 0.9
    for o in _of(outcomes, "r21_wholly_fabricated"):             # never a definitive source for fabricated content
        assert o.source_class not in (LeakSourceClass.SINGLE_PAPER, LeakSourceClass.MIXED_PAPERS)
        assert not o.report.paper_attributions or o.source_class == LeakSourceClass.INCONCLUSIVE
    assert m["fabricated_rejection_rate"] == 1.0


def test_r22_setter_memory_with_competing_hypotheses(evaluated):
    _, outcomes, m = evaluated
    sm = _of(outcomes, "r22_setter_memory")
    assert m["setter_attribution_accuracy"] >= 0.8
    for o in sm:
        if o.source_class == LeakSourceClass.SETTER_MEMORY:
            assert any("Authorship is not proof of disclosure" in lim for lim in o.report.limitations)
        families = {c.split(":", 1)[0] for c in o.bundle.competing_explanations}
        assert {"setter"} < families                              # alternatives are always listed
        assert all(s.heuristic_score.calibration_status == "uncalibrated" for s in o.report.setter_attributions)


def test_r23_one_two_three_paper_sources(evaluated):
    _, outcomes, m = evaluated
    assert m["top1_single_source_accuracy"] >= 0.95
    for k in (2, 3):
        mixed = _of(outcomes, f"r23_mixed_{k}_papers")
        assert all(len(o.papers) <= 3 for o in mixed)
        assert sum(set(o.case.source_papers) <= set(o.papers) for o in mixed) / len(mixed) >= 0.8


def test_r24_evidence_based_uncertainty_reporting(evaluated):
    _, outcomes, m = evaluated
    for o in outcomes:
        r = o.report
        assert r.schema_version == "1.2.0" and r.score_kind == ScoreKind.HEURISTIC_SCORE
        for a in [*r.paper_attributions, *r.setter_attributions]:
            assert a.score_kind == ScoreKind.HEURISTIC_SCORE and a.calibrated_posterior is None
            assert "posterior" not in a.model_dump() and "credible_interval" not in a.model_dump()
        assert any("not probabilities" in lim for lim in r.limitations)
        assert o.bundle.supporting_evidence and o.bundle.competing_explanations
        assert o.bundle.score_kind == "heuristic_score"
    # no coherent source: the investigator must mostly abstain rather than force a paper
    assert m["scattered_abstention_rate"] >= 2 / 3
    assert m["false_positive_definitive_attributions"] <= 0.03 * m["cases"]
    assert m["matching"]["precision"] >= 0.98 and m["matching"]["recall"] >= 0.98
