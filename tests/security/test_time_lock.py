"""R13, R27: independent time release; collusion of all trustees + centre before T fails."""

import time

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.security.keystore import new_signing
from backend.security.package import decrypt_package
from backend.security.primitives import CryptoError, x25519_generate
from tests.security.helpers import EXAM, T, make_centre
from time_service.app import create_app
from time_service.client import TimeNotReached, TimeServiceClient, TimeServiceError, TimeServiceUnavailable
from time_service.clock import ControlledClock, parse_utc


def test_early_reveal_refused_and_release_at_T(world):
    world.time_public()
    with pytest.raises(TimeNotReached) as e:
        world.ts.reveal(EXAM, T)
    assert e.value.seconds_remaining == pytest.approx(3600)
    world.clock.set(parse_utc(T) - 1)
    with pytest.raises(TimeNotReached):
        world.ts.reveal(EXAM, T)
    world.clock.set(parse_utc(T))  # exactly T
    assert len(world.ts.reveal(EXAM, T)) == 32


def test_all_trustees_and_centre_collude_before_T_cannot_decrypt(world):
    """Colluders hold: all 5 shares, the centre credential, the package, every public value.
    They lack only time_priv_T, which the time service refuses to reveal before T."""
    ck = make_centre("C001")
    res = world.provision(ck, deposit=False)
    all_shares = res.shares  # all five trustees
    with pytest.raises(TimeNotReached):
        world.ts.reveal(EXAM, T)
    with pytest.raises(CryptoError, match="time factor missing"):
        decrypt_package(res.package, world.authority.public, ck.x_priv, all_shares, None)
    # Substituting any other X25519 key for the time factor is rejected by the signed commitment ...
    from backend.security.primitives import x25519_clamp
    for _ in range(5):
        guess = x25519_clamp(x25519_generate()[0])  # canonically encoded wrong keys
        with pytest.raises(CryptoError, match="does not match signed commitment"):
            decrypt_package(res.package, world.authority.public, ck.x_priv, all_shares, guess)
    # ... and the time-epoch PUBLIC key (which colluders do have) is not a usable factor.
    epoch_pub = world.ts.epoch_public(EXAM, T)
    with pytest.raises(CryptoError):
        decrypt_package(res.package, world.authority.public, ck.x_priv, all_shares, epoch_pub)


def test_centre_clock_manipulation_cannot_unlock(world, monkeypatch):
    ck = make_centre("C001")
    res = world.provision(ck, deposit=False)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 10 * 365 * 86400)  # centre/caller clock: +10 years
    with pytest.raises(TimeNotReached):
        world.ts.reveal(EXAM, T)  # time service uses its OWN clock
    with pytest.raises(CryptoError):
        decrypt_package(res.package, world.authority.public, ck.x_priv, res.shares, None)


def test_restart_preserves_epoch(tmp_path):
    auth = new_signing("auth")
    clock = ControlledClock(parse_utc(T) - 100)
    app1 = create_app(tmp_path / "ts", auth.public, clock=clock)
    c1 = TimeServiceClient(app1.state.identity_public, client=TestClient(app1))
    pub1 = c1.register(EXAM, T, auth.private)
    app2 = create_app(tmp_path / "ts", auth.public, clock=clock)  # "restart" on same storage
    assert app2.state.identity_public == app1.state.identity_public
    c2 = TimeServiceClient(app2.state.identity_public, client=TestClient(app2))
    assert c2.epoch_public(EXAM, T) == pub1
    assert c2.register(EXAM, T, auth.private) == pub1  # idempotent, NOT regenerated
    clock.set(parse_utc(T))
    from backend.security.primitives import x25519_public_from_private
    assert x25519_public_from_private(c2.reveal(EXAM, T)) == pub1


def test_release_time_cannot_change_and_registration_is_authorised(world):
    world.time_public()
    with pytest.raises(TimeServiceError, match="409"):
        world.ts.register(EXAM, "2027-01-14T09:00:00Z", world.authority.private)
    mallory = new_signing("mallory")
    with pytest.raises(TimeServiceError, match="403"):
        world.ts.register("EX-NEW", T, mallory.private)
    with pytest.raises(TimeServiceError, match="422"):
        world.ts.register("EX-PAST", "2020-01-01T00:00:00Z", world.authority.private)


def test_storage_is_immutable(world):
    world.time_public()
    import sqlite3
    db = sqlite3.connect(str(world.tmp / "ts" / "epochs.sqlite3"))
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("UPDATE epochs SET release_at='2020-01-01T00:00:00Z'")
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("DELETE FROM epochs")


def test_public_key_substitution_detected(world):
    world.time_public()
    impostor = new_signing("impostor")
    client = TimeServiceClient(impostor.public, client=TestClient(world.ts_app))  # pinned key differs
    with pytest.raises(CryptoError):
        client.epoch_public(EXAM, T)
    with pytest.raises(CryptoError):  # asking for a different release context is rejected client-side
        world.ts.epoch_public(EXAM, "2027-01-16T09:00:00Z")


def test_unavailable_time_service_fails_closed(world):
    world.time_public()
    dead = TimeServiceClient(world.ts_app.state.identity_public, base_url="http://127.0.0.1:9", timeout=0.5)
    with pytest.raises(TimeServiceUnavailable):
        dead.reveal(EXAM, T)
    with pytest.raises(TimeServiceUnavailable):
        dead.commitment(EXAM, T)


def test_no_clock_override_surface():
    """Operational entry point exposes no way to pick a clock or supply time."""
    import inspect

    import time_service.__main__ as main_mod
    src = inspect.getsource(main_mod)
    assert "ControlledClock" not in src and "clock" not in src.lower()
    from time_service.app import RegisterRequest
    assert "now" not in RegisterRequest.model_fields and "time" not in RegisterRequest.model_fields
