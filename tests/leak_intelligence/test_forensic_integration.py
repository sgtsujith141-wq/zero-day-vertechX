from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.forensics.integration import (
    GhostTraceAdapter,
    build_forensic_context,
    load_investigator,
)
from backend.forensics.vault import Actor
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

    assert result["adapter_mode"] == "investigate_with_evidence"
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


def test_authenticated_http_leak_path_uses_real_investigator(tmp_path):
    env = _released_environment(tmp_path)
    app = central_api(env)
    with TestClient(app) as client:
        token = app.state.tokens["investigator"]
        headers = {"Authorization": f"Bearer {token}"}
        ctx = app.state.forensics
        inputs = ctx.forensic_inputs(EXAM, Actor("investigator", "investigator"))
        leak = _submission(inputs, "LK-HTTP")
        response = client.post(
            f"/api/v1/exams/{EXAM}/leaks",
            headers=headers,
            json=leak.model_dump(mode="json"),
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["adapter_mode"] == "investigate_with_evidence"
    assert body["report"]["exam_id"] == EXAM
    assert body["submission_evidence_id"].startswith("EVD-")
    env.system.conn.close()
