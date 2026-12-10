"""R01, R02, R10, R14, R15 at full scale: 500 centres (100 offline), 1,500 candidates, 500 frozen
assignments/packages, real separate time-service process, network-blocked offline decryption.

Uses SYNTHETIC papers — says nothing about M2 requirements R03-R09."""

import os

import pytest

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    from scripts.simulate_release import run_simulation
    # T is fixed when the exam is created, BEFORE provisioning (~30 s on a fast laptop; much more on a
    # slower or loaded machine). The pre-T probes need provisioning to finish first, so keep a wide margin.
    return run_simulation(tmp_path_factory.mktemp("sim"), lead_s=float(os.environ.get("GHOST_SIM_LEAD_S", "150")))


def test_population(report):
    assert report["centres"] == 500 and report["offline_centres"] == 100
    assert report["dashboard"]["centres"]["registered"] == 500
    assert report["dashboard"]["centres"]["offline_at_release"] == 100


def test_selection_and_freeze(report):
    assert report["allocation"]["candidates_allocated"] == 1500
    assert report["selection"]["selected"] == 500
    assert report["frozen_assignments"] == 500 and report["packages"] == 500
    assert report["assignment_verification"]["ok"]


def test_online_and_offline_release(report):
    assert report["online"] == report["online"] | {"centres": 400, "succeeded": 400, "success_rate": 1.0}
    off = report["offline"]
    assert off["centres"] == 100 and off["succeeded"] == 100 and off["network_blocked_subprocess"]
    assert report["time_service_stopped_before_offline_decrypt"]


def test_payload_size(report):
    sizes = report["offline_token_sizes"]
    assert sizes["raw_bytes"] == [99] and sizes["base64_bytes"] == [132] and sizes["max_transmitted_bytes"] <= 200


def test_adversarial(report):
    adv = report["adversarial"]
    assert adv["early_release_blocked"] is True, (
        f"provisioning took {report['provisioning_s']} s but T was only {report['lead_s']} s after exam creation; "
        "set GHOST_SIM_LEAD_S higher on this machine")
    assert adv["all_trustees_plus_centre_before_T"] == "blocked (no time factor)"
    for k in ("wrong_centre_token_rejected", "corrupted_token_rejected", "wrong_credential_rejected",
              "forged_centre_request_rejected", "missing_time_factor_rejected", "duplicate_approval_counted_once"):
        assert adv[k] is True, k


def test_audit(report):
    assert report["audit"]["all_verify"]
