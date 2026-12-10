"""GhostVault primitives: thin, validating wrappers over established libraries.

Nothing here is a novel algorithm:
  AES-256-GCM, X25519, HKDF-SHA256, Ed25519  -> `cryptography`
  Shamir secret sharing over GF(2^128)        -> PyCryptodome (Crypto.Protocol.SecretSharing)
  SHA-256 commitments                         -> hashlib, with explicit domain separation
  Sealing (X25519 + HKDF + AES-GCM, ECIES/HPKE-style composition of the above)

All operational randomness comes from `secrets` / os.urandom. Python cannot
guarantee memory zeroisation; callers drop references to secrets as soon as
possible but no stronger claim is made.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
import struct

from Crypto.Protocol.SecretSharing import Shamir
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

DOMAIN_PREFIX = b"ghost-paper/v1/"
KEY_LEN = 32
NONCE_LEN = 12
SHARE_SECRET_LEN = 16
SIGNATURE_LEN = 64


class CryptoError(Exception):
    """Any verification / decoding failure. Messages never include secret material."""


# --------------------------------------------------------------------------- encoding


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(text: str, *, expected_len: int | None = None, what: str = "value") -> bytes:
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError, TypeError) as exc:
        raise CryptoError(f"{what}: invalid base64") from exc
    if expected_len is not None and len(raw) != expected_len:
        raise CryptoError(f"{what}: expected {expected_len} bytes, got {len(raw)}")
    return raw


def random_bytes(n: int) -> bytes:
    return secrets.token_bytes(n)


def domain(label: str) -> bytes:
    if not label or "\x00" in label:
        raise ValueError("bad domain label")
    return DOMAIN_PREFIX + label.encode("ascii") + b"\x00"


def _lp(*parts: bytes) -> bytes:
    """Unambiguous length-prefixed concatenation (u32 big-endian length + bytes)."""
    return b"".join(struct.pack(">I", len(p)) + p for p in parts)


def commit(label: str, *parts: bytes) -> str:
    """Domain-separated SHA-256 commitment over length-prefixed parts -> hex."""
    return hashlib.sha256(domain(label) + _lp(*parts)).hexdigest()


def ct_equal(a: str | bytes, b: str | bytes) -> bool:
    if isinstance(a, str):
        a = a.encode()
    if isinstance(b, str):
        b = b.encode()
    return hmac.compare_digest(a, b)


# --------------------------------------------------------------------------- AES-256-GCM


def aes_gcm_encrypt(key: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes]:
    if len(key) != KEY_LEN:
        raise CryptoError("AES-256-GCM requires a 32-byte key")
    nonce = random_bytes(NONCE_LEN)
    return nonce, AESGCM(key).encrypt(nonce, plaintext, aad)


def aes_gcm_decrypt(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    if len(key) != KEY_LEN or len(nonce) != NONCE_LEN:
        raise CryptoError("bad AES-GCM key or nonce length")
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise CryptoError("authentication failed (AES-GCM tag)") from exc


# --------------------------------------------------------------------------- HKDF


def hkdf_sha256(ikm: bytes, *, salt: bytes, info: bytes, length: int = KEY_LEN) -> bytes:
    if len(salt) < 16:
        raise CryptoError("HKDF salt too short")
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


# --------------------------------------------------------------------------- X25519


def x25519_generate() -> tuple[bytes, bytes]:
    """Return (private_raw32, public_raw32)."""
    sk = X25519PrivateKey.generate()
    return _x_priv_raw(sk), x25519_public_from_private(_x_priv_raw(sk))


def _x_priv_raw(sk: X25519PrivateKey) -> bytes:
    return sk.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())


def _x_priv(raw: bytes) -> X25519PrivateKey:
    if len(raw) != 32:
        raise CryptoError("X25519 private key must be 32 bytes")
    return X25519PrivateKey.from_private_bytes(raw)


def _x_pub(raw: bytes) -> X25519PublicKey:
    if len(raw) != 32:
        raise CryptoError("X25519 public key must be 32 bytes")
    return X25519PublicKey.from_public_bytes(raw)


def x25519_clamp(private_raw: bytes) -> bytes:
    """RFC 7748 scalar clamping. Clamped and unclamped forms are the same key; storing and
    transmitting only the clamped form makes the 32-byte encoding canonical (no malleability)."""
    if len(private_raw) != 32:
        raise CryptoError("X25519 private key must be 32 bytes")
    b = bytearray(private_raw)
    b[0] &= 248
    b[31] &= 127
    b[31] |= 64
    return bytes(b)


def x25519_is_canonical(private_raw: bytes) -> bool:
    return len(private_raw) == 32 and x25519_clamp(private_raw) == private_raw


def x25519_public_from_private(private_raw: bytes) -> bytes:
    return _x_priv(private_raw).public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def x25519_shared(private_raw: bytes, peer_public_raw: bytes) -> bytes:
    """X25519 key agreement. Rejects low-order peer keys (all-zero shared secret)."""
    try:
        shared = _x_priv(private_raw).exchange(_x_pub(peer_public_raw))
    except ValueError as exc:  # cryptography raises on all-zero output
        raise CryptoError("invalid X25519 public key (low-order point)") from exc
    if shared == b"\x00" * 32:
        raise CryptoError("invalid X25519 shared secret")
    return shared


# --------------------------------------------------------------------------- Ed25519


def ed25519_generate() -> tuple[bytes, bytes]:
    sk = Ed25519PrivateKey.generate()
    priv = sk.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    return priv, ed25519_public_from_private(priv)


def ed25519_public_from_private(private_raw: bytes) -> bytes:
    if len(private_raw) != 32:
        raise CryptoError("Ed25519 private key must be 32 bytes")
    return (
        Ed25519PrivateKey.from_private_bytes(private_raw)
        .public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    )


def ed25519_sign(private_raw: bytes, label: str, message: bytes) -> bytes:
    if len(private_raw) != 32:
        raise CryptoError("Ed25519 private key must be 32 bytes")
    return Ed25519PrivateKey.from_private_bytes(private_raw).sign(domain(label) + message)


def ed25519_verify(public_raw: bytes, label: str, message: bytes, signature: bytes) -> None:
    """Raise CryptoError unless signature is valid for (label, message)."""
    if len(public_raw) != 32:
        raise CryptoError("Ed25519 public key must be 32 bytes")
    if len(signature) != SIGNATURE_LEN:
        raise CryptoError("malformed Ed25519 signature")
    try:
        Ed25519PublicKey.from_public_bytes(public_raw).verify(signature, domain(label) + message)
    except (InvalidSignature, ValueError) as exc:
        raise CryptoError("signature verification failed") from exc


def key_id(public_raw: bytes) -> str:
    """Stable short identifier of a public key (not a security boundary)."""
    return hashlib.sha256(b"ghost-paper/v1/key-id\x00" + public_raw).hexdigest()[:16]


# --------------------------------------------------------------------------- Shamir 3-of-5

THRESHOLD = 3
NUM_SHARES = 5


def shamir_split(secret: bytes) -> list[tuple[int, bytes]]:
    """Split a 16-byte secret into 5 shares (index 1..5), any 3 reconstruct.

    PyCryptodome draws polynomial coefficients from a CSPRNG.
    """
    if len(secret) != SHARE_SECRET_LEN:
        raise CryptoError("Shamir secret must be 16 bytes")
    shares = Shamir.split(THRESHOLD, NUM_SHARES, secret)
    return [(int(i), bytes(s)) for i, s in shares]


def shamir_combine(shares: list[tuple[int, bytes]]) -> bytes:
    if len(shares) < THRESHOLD:
        raise CryptoError(f"need at least {THRESHOLD} shares")
    ids = [i for i, _ in shares]
    if len(set(ids)) != len(ids):
        raise CryptoError("duplicate trustee shares")
    if any(not (1 <= i <= NUM_SHARES) for i in ids):
        raise CryptoError("share index out of range")
    if any(len(s) != SHARE_SECRET_LEN for _, s in shares):
        raise CryptoError("malformed share")
    return bytes(Shamir.combine(list(shares[:THRESHOLD])))


# --------------------------------------------------------------------------- sealing


def seal(recipient_x25519_public: bytes, label: str, plaintext: bytes, aad: bytes = b"") -> dict[str, str]:
    """Encrypt to a recipient's X25519 key (ephemeral DH + HKDF + AES-256-GCM)."""
    e_priv, e_pub = x25519_generate()
    z = x25519_shared(e_priv, recipient_x25519_public)
    salt = random_bytes(32)
    key = hkdf_sha256(z, salt=salt, info=domain("seal/" + label) + _lp(e_pub, recipient_x25519_public))
    nonce, ct = aes_gcm_encrypt(key, plaintext, aad)
    return {"epk": b64e(e_pub), "salt": b64e(salt), "nonce": b64e(nonce), "ct": b64e(ct)}


def unseal(recipient_x25519_private: bytes, label: str, sealed: dict[str, str], aad: bytes = b"") -> bytes:
    e_pub = b64d(sealed["epk"], expected_len=32, what="epk")
    salt = b64d(sealed["salt"], expected_len=32, what="salt")
    nonce = b64d(sealed["nonce"], expected_len=NONCE_LEN, what="nonce")
    ct = b64d(sealed["ct"], what="ct")
    my_pub = x25519_public_from_private(recipient_x25519_private)
    z = x25519_shared(recipient_x25519_private, e_pub)
    key = hkdf_sha256(z, salt=salt, info=domain("seal/" + label) + _lp(e_pub, my_pub))
    return aes_gcm_decrypt(key, nonce, ct, aad)
