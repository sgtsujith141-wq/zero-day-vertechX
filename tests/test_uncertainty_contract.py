"""Schema v1.2.0 (D046): heuristic scores and calibrated posteriors are distinct, strictly validated."""

import pytest
from pydantic import ValidationError

from backend.schemas.examples import example_leak_report
from backend.schemas.models import (CalibratedPosterior, HeuristicScore, LeakReport, PaperAttribution, ScoreKind,
                                    SetterAttribution)

BASE = dict(paper_id="P0002", centre_ids=["C001"], matched_question_count=18, unique_evidence_count=6)
H = {"value": 0.7, "method": "ranking"}
C = {"probability": 0.8, "credible_interval": (0.7, 0.9), "credible_level": 0.9, "calibration_reference": "CAL-1"}


def test_heuristic_has_no_probability_or_interval():
    a = PaperAttribution(**BASE, score_kind="heuristic_score", heuristic_score=H)
    d = a.model_dump()
    assert a.heuristic_score.calibration_status == "uncalibrated"
    assert "posterior" not in d and "credible_interval" not in d["heuristic_score"] and d["calibrated_posterior"] is None
    for extra in ({"probability": 0.7}, {"credible_interval": (0.1, 0.9)}, {"calibration_status": "calibrated"}):
        with pytest.raises(ValidationError):
            HeuristicScore(**H, **extra)


def test_calibrated_posterior_requires_interval_level_and_reference():
    a = PaperAttribution(**BASE, score_kind="calibrated_posterior", calibrated_posterior=C)
    assert a.calibrated_posterior.probability == 0.8
    for k in ("credible_interval", "credible_level", "calibration_reference"):
        with pytest.raises(ValidationError):
            CalibratedPosterior(**{x: v for x, v in C.items() if x != k})
    for bad in ({"credible_interval": (0.85, 0.9)}, {"credible_interval": (0.7, 1.2)}, {"credible_level": 1.0}):
        with pytest.raises(ValidationError):
            CalibratedPosterior(**{**C, **bad})


@pytest.mark.parametrize("kw", [
    {"score_kind": "heuristic_score"},                                            # missing representation
    {"score_kind": "heuristic_score", "calibrated_posterior": C},                  # wrong representation
    {"score_kind": "heuristic_score", "heuristic_score": H, "calibrated_posterior": C},  # both
    {"score_kind": "calibrated_posterior", "heuristic_score": H},
    {"heuristic_score": H},                                                        # score_kind is explicit
    {"score_kind": "heuristic_score", "heuristic_score": H, "posterior": 0.9},    # v1.1.0 field rejected
    {"score_kind": "heuristic_score", "heuristic_score": H, "credible_interval": (0.1, 0.9)},
    {"score_kind": "probability", "heuristic_score": H},
])
def test_strict_attribution_validation(kw):
    with pytest.raises(ValidationError):
        PaperAttribution(**BASE, **kw)


def test_setter_attribution_same_rules():
    SetterAttribution(setter_id="S01", matched_question_count=3, score_kind="heuristic_score", heuristic_score=H)
    with pytest.raises(ValidationError):
        SetterAttribution(setter_id="S01", matched_question_count=3, posterior=0.05)


def test_report_kind_must_match_every_attribution():
    r = example_leak_report()
    assert r.score_kind is ScoreKind.HEURISTIC_SCORE and r.schema_version == "1.2.0"
    d = r.model_dump(mode="json")
    d["score_kind"] = "calibrated_posterior"
    with pytest.raises(ValidationError, match="score_kind"):
        LeakReport.model_validate(d)
    d = r.model_dump(mode="json")
    del d["score_kind"]
    with pytest.raises(ValidationError):
        LeakReport.model_validate(d)
    d = r.model_dump(mode="json")
    d["schema_version"] = "1.1.0"
    with pytest.raises(ValidationError):
        LeakReport.model_validate(d)
