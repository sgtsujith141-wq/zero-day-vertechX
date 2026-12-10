"""D037: the pre-T rejection probe must really run before T, and a too-short lead must FAIL loudly
(never pass silently). Small scale (6 centres) to keep this fast; real separate time-service process."""

import pytest

from scripts.simulate_release import run_simulation

pytestmark = pytest.mark.slow


def test_tiny_lead_never_reports_an_unexecuted_probe_as_passed(tmp_path):
    """1 s lead (the time service refuses T <= now, so overrun cannot be forced deterministically).
    Whichever way the race goes, the report must be honest and the time lock must hold."""
    rep = run_simulation(tmp_path / "short", lead_s=1, n_centres=6, n_offline=2)
    adv = rep["adversarial"]
    if adv["early_release_blocked"] is True:   # probe executed before T and was refused
        assert adv["all_trustees_plus_centre_before_T"] == "blocked (no time factor)"
    else:                                      # provisioning overran T: explicitly NOT a pass
        assert str(adv["early_release_blocked"]).startswith("not tested")
        assert "all_trustees_plus_centre_before_T" not in adv
    assert rep["online"]["success_rate"] == 1.0 and rep["offline"]["success_rate"] == 1.0


def test_adequate_lead_executes_pre_T_probe(tmp_path):
    rep = run_simulation(tmp_path / "ok", lead_s=30, n_centres=6, n_offline=2)
    assert rep["seconds_before_T_when_ready"] > 0
    assert rep["adversarial"]["early_release_blocked"] is True
    assert rep["adversarial"]["all_trustees_plus_centre_before_T"] == "blocked (no time factor)"
    assert rep["provisioning_s"] < rep["lead_s"]
