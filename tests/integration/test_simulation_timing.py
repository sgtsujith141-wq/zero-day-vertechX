"""D037: the pre-T rejection probe must really run before T, and a too-short lead must FAIL loudly
(never pass silently). Small scale (6 centres) to keep this fast; real separate time-service process."""

import pytest

from scripts.simulate_release import run_simulation

pytestmark = pytest.mark.slow


def test_too_short_lead_is_reported_as_not_tested(tmp_path):
    rep = run_simulation(tmp_path / "short", lead_s=1, n_centres=6, n_offline=2)
    adv = rep["adversarial"]
    assert adv["early_release_blocked"] != True  # noqa: E712 — explicitly NOT a pass
    assert str(adv["early_release_blocked"]).startswith("not tested")
    assert rep["seconds_before_T_when_ready"] <= 0 < rep["provisioning_s"]
    # the time lock itself still held: everything released only after T
    assert rep["online"]["success_rate"] == 1.0 and rep["offline"]["success_rate"] == 1.0


def test_adequate_lead_executes_pre_T_probe(tmp_path):
    rep = run_simulation(tmp_path / "ok", lead_s=30, n_centres=6, n_offline=2)
    assert rep["seconds_before_T_when_ready"] > 0
    assert rep["adversarial"]["early_release_blocked"] is True
    assert rep["adversarial"]["all_trustees_plus_centre_before_T"] == "blocked (no time factor)"
    assert rep["provisioning_s"] < rep["lead_s"]
