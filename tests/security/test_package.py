"""R12, R16, R25: D008 package encryption and authenticated decryption."""

import itertools
import json

import pytest

from backend.schemas.models import EncryptedPackage
from backend.schemas.token_codec import decode_token, encode_token
from backend.security.package import build_token, decrypt_package, decrypt_with_token, verify_package
from backend.security.primitives import CryptoError, b64d, b64e, x25519_generate
from tests.security.helpers import EXAM, T, make_centre, make_paper


@pytest.fixture
def setup(world):
    ck = make_centre("C001")
    res = world.provision(ck, deposit=False)
    world.clock.set(world.clock.now() + 7200)  # past T on the TIME SERVICE clock
    tpriv = world.ts.reveal(EXAM, T)
    return world, ck, res, tpriv


def test_roundtrip(setup):
    world, ck, res, tpriv = setup
    paper = decrypt_package(res.package, world.authority.public, ck.x_priv, res.shares[:3], tpriv)
    assert paper == make_paper()


def test_all_ten_trustee_combinations_decrypt(setup):
    world, ck, res, tpriv = setup
    combos = list(itertools.combinations(res.shares, 3))
    assert len(combos) == 10
    for combo in combos:
        assert decrypt_package(res.package, world.authority.public, ck.x_priv, list(combo), tpriv).paper_id == "P0001"


@pytest.mark.parametrize("k", [0, 1, 2])
def test_fewer_than_three_shares_fail(setup, k):
    world, ck, res, tpriv = setup
    with pytest.raises(CryptoError):
        decrypt_package(res.package, world.authority.public, ck.x_priv, res.shares[:k], tpriv)


def test_duplicate_shares_fail(setup):
    world, ck, res, tpriv = setup
    s = res.shares
    with pytest.raises(CryptoError, match="duplicate"):
        decrypt_package(res.package, world.authority.public, ck.x_priv, [s[0], s[0], s[1]], tpriv)


def test_corrupted_share_fails(setup):
    world, ck, res, tpriv = setup
    i, share = res.shares[0]
    bad = [(i, bytes([share[0] ^ 1]) + share[1:])] + res.shares[1:3]
    with pytest.raises(CryptoError, match="commitment"):
        decrypt_package(res.package, world.authority.public, ck.x_priv, bad, tpriv)
    # share relabelled as another trustee also fails
    with pytest.raises(CryptoError):
        decrypt_package(res.package, world.authority.public, ck.x_priv,
                        [(4, res.shares[0][1]), res.shares[1], res.shares[2]], tpriv)


def test_wrong_centre_credential_fails(setup):
    world, ck, res, tpriv = setup
    other = make_centre("C002")
    with pytest.raises(CryptoError):
        decrypt_package(res.package, world.authority.public, other.x_priv, res.shares[:3], tpriv)
    rnd, _ = x25519_generate()
    with pytest.raises(CryptoError):
        decrypt_package(res.package, world.authority.public, rnd, res.shares[:3], tpriv)


def test_missing_or_wrong_time_factor_fails(setup):
    world, ck, res, tpriv = setup
    with pytest.raises(CryptoError, match="missing"):
        decrypt_package(res.package, world.authority.public, ck.x_priv, res.shares[:3], None)
    wrong, _ = x25519_generate()
    with pytest.raises(CryptoError, match="time factor"):
        decrypt_package(res.package, world.authority.public, ck.x_priv, res.shares[:3], wrong)


MUTATIONS = {
    "context.paper_id": lambda d: d["context"].__setitem__("paper_id", "P0002"),
    "context.centre_id": lambda d: d["context"].__setitem__("centre_id", "C002"),
    "context.exam_id": lambda d: d["context"].__setitem__("exam_id", "EX-OTHER"),
    "context.release_at": lambda d: d["context"].__setitem__("release_at", "2027-01-15T08:00:00Z"),
    "context.package_id": lambda d: d["context"].__setitem__("package_id", "PKG-X"),
    "nonce": lambda d: d.__setitem__("nonce_b64", b64e(b"\x00" * 12)),
    "salt": lambda d: d.__setitem__("hkdf_salt_b64", b64e(b"\x00" * 32)),
    "ephemeral": lambda d: d.__setitem__("ephemeral_x25519_public_b64", b64e(x25519_generate()[1])),
    "share_commitment": lambda d: d["trustee_share_commitments"].__setitem__("1", "0" * 64),
    "time_commitment": lambda d: d.__setitem__("time_factor_commitment", "0" * 64),
    "created_at": lambda d: d.__setitem__("created_at", "2020-01-01T00:00:00Z"),
}


@pytest.mark.parametrize("field", sorted(MUTATIONS))
def test_modified_package_fields_fail_signature(setup, field):
    world, ck, res, tpriv = setup
    d = res.package.model_dump(mode="json")
    MUTATIONS[field](d)
    pkg = EncryptedPackage.model_validate(d)
    with pytest.raises(CryptoError):
        decrypt_package(pkg, world.authority.public, ck.x_priv, res.shares[:3], tpriv)


def test_modified_ciphertext_fails_even_with_hash_updated(setup):
    """Re-signing is impossible without the authority key; a forged hash fails signature."""
    world, ck, res, tpriv = setup
    d = res.package.model_dump(mode="json")
    ct = bytearray(b64d(d["ciphertext_b64"]))
    ct[10] ^= 1
    d["ciphertext_b64"] = b64e(bytes(ct))
    with pytest.raises(CryptoError):
        decrypt_package(EncryptedPackage.model_validate(d), world.authority.public, ck.x_priv, res.shares[:3], tpriv)


def test_package_signed_by_untrusted_key_rejected(setup):
    world, ck, res, tpriv = setup
    from backend.security.keystore import new_signing
    mallory = new_signing("mallory")
    with pytest.raises(CryptoError, match="untrusted"):
        verify_package(res.package, mallory.public)


def test_token_roundtrip_and_binding(setup):
    world, ck, res, tpriv = setup
    tok = build_token(res.package, res.shares[1:4], tpriv, offline=True)
    raw = encode_token(tok)
    assert len(raw) == 99
    assert decrypt_with_token(res.package, decode_token(raw), world.authority.public, ck.x_priv).paper_id == "P0001"


def test_wrong_exam_paper_package_tokens_fail(world):
    ck = make_centre("C001")
    a = world.provision(ck, package_id="PKG-A", deposit=False)
    b = world.provision(ck, make_paper("P0002"), package_id="PKG-B", deposit=False)
    other_exam = world.provision(ck, make_paper(exam_id="EX-OTHER"), exam_id="EX-OTHER", deposit=False)
    world.clock.set(world.clock.now() + 7200)
    tpriv = world.ts.reveal(EXAM, T)
    tok_b = build_token(b.package, b.shares[:3], tpriv)
    with pytest.raises(CryptoError):  # different paper / package
        decrypt_with_token(a.package, tok_b, world.authority.public, ck.x_priv)
    tok_x = build_token(other_exam.package, other_exam.shares[:3], world.ts.reveal("EX-OTHER", T))
    with pytest.raises(CryptoError):  # different exam
        decrypt_with_token(a.package, tok_x, world.authority.public, ck.x_priv)
    # same paper, different package id: header passes routing fields but context tag/commitments fail
    a2 = world.provision(ck, package_id="PKG-A2", deposit=False)
    tok_a2 = build_token(a2.package, a2.shares[:3], tpriv)
    with pytest.raises(CryptoError):
        decrypt_with_token(a.package, tok_a2, world.authority.public, ck.x_priv)


def test_package_excludes_protected_metadata_and_plaintext(setup):
    world, ck, res, tpriv = setup
    text = res.package.model_dump_json()
    for forbidden in ("correct_option", "difficulty", "setter_id", "SYNTHETIC] Placeholder", "private"):
        assert forbidden not in text
    assert set(json.loads(text)) == set(EncryptedPackage.model_fields)


def test_provisioning_rejects_centre_with_bad_credential_commitment(world):
    from backend.schemas.models import Centre
    ck = make_centre("C001")
    bad = Centre.model_validate({**ck.centre.model_dump(mode="json"), "credential_commitment": "0" * 64})
    from tests.security.helpers import CentreKeys
    with pytest.raises(CryptoError, match="credential"):
        world.provision(CentreKeys(bad, ck.x_priv, ck.ed_priv), deposit=False)
