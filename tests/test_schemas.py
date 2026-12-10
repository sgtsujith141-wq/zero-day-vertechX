"""Shared contract validation: fixtures, JSON Schemas, structural invariants."""

import json
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError

from backend.schemas import export
from backend.schemas.common import SCHEMA_VERSION
from backend.schemas.examples import FIXTURE_MODEL, build_examples, example_paper
from backend.schemas.models import (
    CONTRACT_MODELS,
    CentreAssignment,
    ComplianceResult,
    DistributedPaper,
    FairnessReport,
    Paper,
    QuestionContent,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
REQUIRED = {
    "Question", "Paper", "FairnessReport", "Centre", "CentreAssignment", "EncryptedPackage",
    "TrusteeApproval", "ReleaseToken", "AuditEvent", "LeakReport", "ComplianceResult",
}


def test_all_required_contracts_exist():
    assert REQUIRED <= set(CONTRACT_MODELS)


def test_generated_files_up_to_date():
    assert export.main(["--check"]) == 0


@pytest.mark.parametrize("fixture", sorted(FIXTURE_MODEL))
def test_fixture_validates(fixture):
    data = json.loads((FIXTURES / f"{fixture}.json").read_text())
    model = CONTRACT_MODELS[FIXTURE_MODEL[fixture]]
    obj = model.model_validate(data)
    assert obj.schema_version == SCHEMA_VERSION
    schema = json.loads((ROOT / "backend/schemas/json" / f"{FIXTURE_MODEL[fixture]}.v1.json").read_text())
    jsonschema.validate(data, schema)
    # round trip is lossless
    assert obj.model_dump(mode="json") == data


def test_every_contract_has_a_fixture():
    assert set(FIXTURE_MODEL.values()) == set(CONTRACT_MODELS)


def test_unknown_fields_rejected():
    data = json.loads((FIXTURES / "centre.json").read_text())
    data["private_key"] = "x"
    with pytest.raises(ValidationError):
        CONTRACT_MODELS["Centre"].model_validate(data)


def test_distributed_content_has_no_protected_fields():
    protected = {"correct_option", "difficulty", "setter_id"}
    for model in (QuestionContent, DistributedPaper):
        text = json.dumps(model.model_json_schema())
        for field in protected:
            assert f'"{field}"' not in text, f"{model.__name__} exposes {field}"


def test_paper_rejects_seventh_question_from_one_setter():
    data = example_paper().model_dump(mode="json")
    data["setter_counts"] = {"S01": 7, "S02": 5, **{f"S{i:02d}": 6 for i in range(3, 16)}}
    with pytest.raises(ValidationError, match="1..6"):
        Paper.model_validate(data)


def test_paper_rejects_duplicate_questions():
    data = example_paper().model_dump(mode="json")
    data["question_ids"][1] = data["question_ids"][0]
    with pytest.raises(ValidationError, match="unique"):
        Paper.model_validate(data)


def test_distributed_paper_rejects_topic_imbalance():
    data = build_examples()["distributed_paper"].model_dump(mode="json")
    data["questions"][0]["topic_id"] = "T02"
    with pytest.raises(ValidationError, match="9 questions per"):
        DistributedPaper.model_validate(data)


def test_fairness_report_cannot_pass_with_large_spread():
    data = build_examples()["fairness_report"].model_dump(mode="json")
    data["spreads"][0].update(max_expected_score=25.0, min_expected_score=24.0, spread=1.0)
    with pytest.raises(ValidationError, match="exceeds"):
        FairnessReport.model_validate(data)


def test_assignment_selected_must_be_candidate():
    data = build_examples()["centre_assignment"].model_dump(mode="json")
    data["selected_paper_id"] = "P0999"
    with pytest.raises(ValidationError):
        CentreAssignment.model_validate(data)


def test_compliance_overall_cannot_claim_pass_with_pending():
    data = build_examples()["compliance_result"].model_dump(mode="json")
    data["overall_status"] = "pass"
    with pytest.raises(ValidationError):
        ComplianceResult.model_validate(data)
