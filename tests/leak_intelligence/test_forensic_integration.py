from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.forensics.integration import (
    GhostTraceAdapter,
    build_forensic_context,
    load_investigator,
)
from backend.forensics.vault import Actor, EvidenceForbidden, EvidenceNotFound
from backend.leak_intelligence.ingestion import EvidenceIngestionError
from backend.schemas.models import LeakSubmission
from tests.forensics.helpers import central_api
from tests.harness import EXAM, build, to_state


def _released_environment(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.system.release_online(EXAM, "C001")
    return env


def _submission(inputs, leak_id: str) -> LeakSubmission:
    paper = inputs.papers[0]
    question_map = {q.content.question_id: q for q in inputs.bank}
    return LeakSubmission(
        leak_id=leak_id,
        exam_id=inputs.exam_id,
        received_at="2027-03-01T10:00:00Z",
        items=[question_map[qid].content.stem for qid in paper.question_ids[:20]],
    )


def test_real_ghosttrace_adapter_uses_evidence_aware_contract(tmp_path):
    env = _released_environment(tmp_path)
    ctx = build_forensic_context(env.system)
    investigator = load_investigator()
    inputs = ctx.forensic_inputs(EXAM, Actor("investigator", "test-investigator"))
    leak = _submission(inputs, "LK-ADAPTER")

    result = GhostTraceAdapter(investigator, ctx).investigate(
        EXAM, leak, Actor("investigator", "test-investigator")
    )

    assert result["adapter_mode"] == "investigate_forensic_details"
    assert result["report"]["exam_id"] == EXAM
    assert result["report"]["leak_id"] == leak.leak_id
    assert result["evidence_context"]["access_basis"] == "post_release"
    assert any("token issuance alone does not confirm decryption" in item
               for item in result["report"]["limitations"])
    assert any(inputs.release_evidence.snapshot_sha256 in item
               for item in result["report"]["limitations"])
    assert any(item.startswith("Audit snapshot ") for item in result["report"]["limitations"]), (
        result["report"]["limitations"]
    )
    assignment_limitation = next(
        item for item in result["report"]["limitations"]
        if item.startswith("M1 signed assignment commitment")
    )
    assert "not distribution, release, decryption, or disclosure" in assignment_limitation

    bundle_id = result["evidence_bundle_id"]
    assert bundle_id
    metadata = ctx.vault.metadata(EXAM, bundle_id, Actor("investigator", "test-investigator"))
    assert metadata.exam_id == EXAM
    assert ctx.vault.verify(EXAM, bundle_id, Actor("investigator", "test-investigator"))[
        "integrity_status"
    ] == "intact"
    bundle = json.loads(
        ctx.vault.retrieve(
            EXAM,
            bundle_id,
            Actor("investigator", "test-investigator"),
            purpose="verify GhostTrace evidence bundle",
        )
    )
    assert bundle["exam_id"] == EXAM
    assert bundle["leak_id"] == leak.leak_id
    assert assignment_limitation in bundle["limitations"]
    # schema v1.2.0 (D046) in BOTH the returned report and the vaulted (encrypted) bundle
    report = result["report"]
    assert report["schema_version"] == "1.2.0" and report["score_kind"] == "heuristic_score"
    for att in [*report["paper_attributions"], *report["setter_attributions"]]:
        assert att["score_kind"] == "heuristic_score" and att["calibrated_posterior"] is None
        assert att["heuristic_score"]["calibration_status"] == "uncalibrated"
        assert "posterior" not in att and "credible_interval" not in att
    assert report["paper_attributions"], "a clean 20-item leak must rank at least one source paper"
    assert bundle["score_kind"] == "heuristic_score" and bundle["calibration_status"] == "uncalibrated"
    assert not any(k.endswith("_posterior") for k in bundle)
    with pytest.raises(EvidenceForbidden):
        ctx.vault.retrieve(
            EXAM,
            bundle_id,
            Actor("ghostbrain", "ghostbrain"),
            purpose="attempt unauthorized bundle access",
        )
    with pytest.raises(EvidenceNotFound):
        ctx.vault.metadata("EX-OTHER", bundle_id, Actor("investigator", "test-investigator"))
    env.system.conn.close()


def test_evidence_aware_investigation_rejects_mismatched_setter_portfolios(tmp_path):
    env = _released_environment(tmp_path)
    ctx = build_forensic_context(env.system)
    investigator = load_investigator()
    actor = Actor("investigator", "test-investigator")
    inputs = ctx.forensic_inputs(EXAM, actor)
    leak = _submission(inputs, "LK-SCOPE")

    forged_inputs = replace(inputs, setter_portfolios={})
    with pytest.raises(EvidenceIngestionError, match="setter portfolios"):
        investigator.investigate_with_evidence(leak, forged_inputs)

    paper_membership = dict(inputs.paper_membership)
    paper_membership[inputs.papers[0].paper_id] = ("Q-OUT-OF-SCOPE",)
    with pytest.raises(EvidenceIngestionError, match="membership mismatch"):
        investigator.investigate_with_evidence(
            leak,
            replace(inputs, paper_membership=paper_membership),
        )

    paper_id = inputs.papers[0].paper_id
    forged_fingerprints = dict(inputs.paper_fingerprints)
    forged_fingerprints[paper_id] = "0" * 64
    with pytest.raises(EvidenceIngestionError, match="fingerprint mismatch"):
        investigator.investigate_with_evidence(
            leak,
            replace(inputs, paper_fingerprints=forged_fingerprints),
        )

    env.system.conn.close()


def test_evidence_aware_investigation_rejects_cross_exam_leak(tmp_path):
    env = _released_environment(tmp_path)
    ctx = build_forensic_context(env.system)
    investigator = load_investigator()
    actor = Actor("investigator", "test-investigator")
    inputs = ctx.forensic_inputs(EXAM, actor)
    leak = _submission(inputs, "LK-CROSS-EXAM").model_copy(
        update={"exam_id": "EX-OTHER"}
    )

    with pytest.raises(EvidenceIngestionError, match="exam_id"):
        investigator.investigate_with_evidence(leak, inputs)

    env.system.conn.close()


@pytest.mark.parametrize(
    ("assignment_verification", "expected_prefix"),
    [
        (None, "M1 signed assignment verification is unavailable or incomplete"),
        (
            {
                "signed_root_sha256": "a" * 64,
                "signature_valid": False,
                "recomputed_root_matches": True,
                "proofs_valid": {"C001": True},
                "all_valid": False,
            },
            "M1 signed assignment verification reported an invalid",
        ),
    ],
)
def test_assignment_verification_status_is_reported_without_inferring_guilt(
    tmp_path, assignment_verification, expected_prefix
):
    env = _released_environment(tmp_path)
    ctx = build_forensic_context(env.system)
    actor = Actor("investigator", "test-investigator")
    inputs = ctx.forensic_inputs(EXAM, actor)
    inputs = replace(inputs, assignment_verification=assignment_verification)
    leak = _submission(inputs, "LK-ASSIGNMENT-STATUS")

    report, bundle = load_investigator().investigate_forensic_details(leak, inputs)

    limitation = next(item for item in report.limitations if item.startswith(expected_prefix))
    assert "not proof of" in limitation or "not evidence of disclosure" in limitation
    assert limitation in bundle.limitations
    env.system.conn.close()


def test_authenticated_http_leak_path_uses_real_investigator(tmp_path):
    env = _released_environment(tmp_path)
    app = central_api(env)
    with TestClient(app) as client:
        token = app.state.tokens["investigator"]
        headers = {"Authorization": f"Bearer {token}"}
        ctx = app.state.forensics
        inputs = ctx.forensic_inputs(EXAM, Actor("investigator", "investigator"))
        leak = _submission(inputs, "LK-HTTP")
        submitted_stem = leak.items[0]
        response = client.post(
            f"/api/v1/exams/{EXAM}/leaks",
            headers=headers,
            json=leak.model_dump(mode="json"),
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["adapter_mode"] == "investigate_forensic_details"
    assert body["report"]["exam_id"] == EXAM
    assert body["submission_evidence_id"].startswith("EVD-")
    assert body["evidence_bundle_id"].startswith("EVD-")
    assert submitted_stem not in json.dumps(body)
    env.system.conn.close()
