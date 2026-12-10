"""R26: established primitives, correct rejection behaviour."""

import itertools

import pytest

from backend.security import primitives as p
from backend.security.primitives import CryptoError


def test_aes_gcm_roundtrip_and_tamper():
    key = p.random_bytes(32)
    nonce, ct = p.aes_gcm_encrypt(key, b"paper", b"aad")
    assert p.aes_gcm_decrypt(key, nonce, ct, b"aad") == b"paper"
    with pytest.raises(CryptoError):
        p.aes_gcm_decrypt(key, nonce, ct, b"other-aad")
    bad = bytearray(ct)
    bad[0] ^= 1
    with pytest.raises(CryptoError):
        p.aes_gcm_decrypt(key, nonce, bytes(bad), b"aad")
    with pytest.raises(CryptoError):
        p.aes_gcm_encrypt(b"short", b"x", b"")


def test_nonces_and_keys_are_fresh():
    key = p.random_bytes(32)
    nonces = {p.aes_gcm_encrypt(key, b"x", b"")[0] for _ in range(200)}
    assert len(nonces) == 200
    assert len({p.x25519_generate()[0] for _ in range(50)}) == 50


def test_x25519_agreement_and_low_order_rejection():
    a, A = p.x25519_generate()
    b, B = p.x25519_generate()
    assert p.x25519_shared(a, B) == p.x25519_shared(b, A)
    for low_order in (b"\x00" * 32, b"\x01" + b"\x00" * 31):
        with pytest.raises(CryptoError):
            p.x25519_shared(a, low_order)
    with pytest.raises(CryptoError):
        p.x25519_shared(a, b"\x01" * 31)


def test_ed25519_sign_verify_forgery_and_domain_separation():
    sk, pk = p.ed25519_generate()
    sig = p.ed25519_sign(sk, "label-a", b"msg")
    p.ed25519_verify(pk, "label-a", b"msg", sig)
    with pytest.raises(CryptoError):
        p.ed25519_verify(pk, "label-b", b"msg", sig)  # domain separation
    with pytest.raises(CryptoError):
        p.ed25519_verify(pk, "label-a", b"msg2", sig)
    with pytest.raises(CryptoError):
        p.ed25519_verify(pk, "label-a", b"msg", sig[:-1])  # malformed
    _, other = p.ed25519_generate()
    with pytest.raises(CryptoError):
        p.ed25519_verify(other, "label-a", b"msg", sig)


def test_hkdf_binding():
    salt = p.random_bytes(32)
    k1 = p.hkdf_sha256(b"ikm", salt=salt, info=b"a")
    assert len(k1) == 32
    assert k1 != p.hkdf_sha256(b"ikm", salt=salt, info=b"b")
    with pytest.raises(CryptoError):
        p.hkdf_sha256(b"ikm", salt=b"short", info=b"a")


def test_shamir_all_ten_combinations_and_threshold():
    secret = p.random_bytes(16)
    shares = p.shamir_split(secret)
    assert [i for i, _ in shares] == [1, 2, 3, 4, 5]
    combos = list(itertools.combinations(shares, 3))
    assert len(combos) == 10
    for combo in combos:
        assert p.shamir_combine(list(combo)) == secret
    for k in (0, 1, 2):
        with pytest.raises(CryptoError):
            p.shamir_combine(shares[:k])
    with pytest.raises(CryptoError):
        p.shamir_combine([shares[0], shares[0], shares[1]])
    # two independent splits of the same secret produce different shares
    assert p.shamir_split(secret) != shares


def test_commitment_is_unambiguous():
    assert p.commit("x", b"ab", b"c") != p.commit("x", b"a", b"bc")
    assert p.commit("x", b"a") != p.commit("y", b"a")


def test_seal_unseal():
    sk, pk = p.x25519_generate()
    sealed = p.seal(pk, "t", b"share", aad=b"PKG-1")
    assert p.unseal(sk, "t", sealed, aad=b"PKG-1") == b"share"
    with pytest.raises(CryptoError):
        p.unseal(sk, "t", sealed, aad=b"PKG-2")
    other, _ = p.x25519_generate()
    with pytest.raises(CryptoError):
        p.unseal(other, "t", sealed, aad=b"PKG-1")


def test_strict_base64():
    with pytest.raises(CryptoError):
        p.b64d("not base64!!")
    with pytest.raises(CryptoError):
        p.b64d(p.b64e(b"x" * 31), expected_len=32)
