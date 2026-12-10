"""Backend half of R28: compliance statuses come from the matrix AND live measurements.
The frontend half is frontend/e2e-live/live.spec.ts (runs against a live backend)."""

from backend.core.compliance import evaluate
from tests.harness import EXAM, build, to_state
from tests.requirements_matrix import REQUIREMENTS


def test_statuses_are_live_and_honest(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    env.system.issue_offline_token(EXAM, "C006")
    res = evaluate(env.system, EXAM)
    by = {c.requirement_id: c for c in res.checks}
    assert set(by) == set(REQUIREMENTS)
    # small deployment: 6 centres -> R01/R02 live checks FAIL even though the code requirement is implemented
    assert by["R01"].status.value == "fail" and "6 centres" in by["R01"].measured_value
    assert by["R02"].status.value == "fail"
    # no chain configured -> R17 cannot pass
    assert by["R17"].status.value == "fail" and "anchored=False" in by["R17"].measured_value
    assert by["R14"].status.value == "pass" and "132 B" in by["R14"].measured_value
    assert by["R18"].status.value == "pass"
    # M2 requirements are implemented, but this exam uses SYNTHETIC fixtures -> live check FAILS (never passes)
    for rid in ("R03", "R04", "R05", "R06", "R07", "R08", "R09"):
        assert by[rid].status.value == "fail" and "not GhostForge" in by[rid].measured_value, rid
    # R19-R24: implemented on independent synthetic acceptance evidence (D048); labelled synthetic, never "real-world"
    for rid in ("R19", "R20", "R21", "R22", "R23", "R24"):
        assert by[rid].status.value == "pass" and "Synthetic only" in by[rid].evidence, rid
        assert by[rid].test_ref.endswith("test_acceptance_r19_r24.py")
    assert by["R28"].status.value == "pass"  # frontend live acceptance recorded in the matrix
    assert res.overall_status.value == "fail"
