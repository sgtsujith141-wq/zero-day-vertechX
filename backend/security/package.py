"""GhostVault: D008 three-factor package encryption and authenticated decryption.

    K = HKDF-SHA256(ikm  = S_trust(16) || Z_centre(32) || Z_time(32),
                    salt = fresh 32 B,
                    info = domain("package-key") || lp(canonical ReleaseContext,
                           e_pub, centre_pub, time_pub))
    ciphertext = AES-256-GCM(K, fresh 96-bit nonce, canonical DistributedPaper,
                             AAD = domain("package-aad") || canonical ReleaseContext)
    manifest signature = Ed25519(authority, domain("package-manifest"),
                                 canonical package without signature_b64)

S_trust is Shamir-split 3-of-5; Z_centre = X25519(e, centre_pub);
Z_time = X25519(e, time_pub_T). The provisioning step necessarily knows
plaintext and all factors (trusted provisioning, docs/THREAT_MODEL.md).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone

from backend.schemas.canonical import canonical_json, sha256_hex
from backend.schemas.models import Centre, DistributedPaper, EncryptedPackage, ReleaseContext, ReleaseToken

from .primitives import (
    CryptoError,
    _lp,
    aes_gcm_decrypt,
    aes_gcm_encrypt,
    b64d,
    b64e,
    commit,
    ct_equal,
    domain,
    ed25519_sign,
    ed25519_verify,
    hkdf_sha256,
    key_id,
    random_bytes,
    shamir_combine,
    shamir_split,
    x25519_generate,
    x25519_is_canonical,
    x25519_public_from_private,
    x25519_shared,
)

MANIFEST_LABEL = "package-manifest"
TOKEN_VERSION = 1
FLAG_OFFLINE = 0x01
KNOWN_FLAGS = FLAG_OFFLINE


# --------------------------------------------------------------------------- context helpers


def context_bytes(ctx: ReleaseContext) -> bytes:
    """Canonical context incl. schema_version (contract version binding)."""
    return canonical_json(ctx)


def context_tag(ctx: ReleaseContext) -> str:
    """4-byte ROUTING identifier only. Security comes from HKDF info + AAD + commitments."""
    return hashlib.sha256(domain("context-tag") + context_bytes(ctx)).hexdigest()[:8]


def exam_short_id(exam_id: str) -> int:
    return int.from_bytes(hashlib.sha256(domain("exam-short") + exam_id.encode()).digest()[:2], "big")


def release_epoch(ctx: ReleaseContext) -> int:
    return int(datetime.strptime(ctx.release_at[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


def share_commitment(ctx: ReleaseContext, trustee_id: int, share: bytes) -> str:
    return commit("share", context_bytes(ctx), bytes([trustee_id]), share)


def time_commitment(exam_id: str, release_at: str, time_public: bytes) -> str:
    return commit("time-epoch-public", exam_id.encode(), release_at.encode(), time_public)


def centre_credential_commitment(centre_id: str, x25519_pub: bytes, ed25519_pub: bytes) -> str:
    return commit("centre-credential", centre_id.encode(), x25519_pub, ed25519_pub)


def package_sha256(pkg: EncryptedPackage) -> str:
    """Commitment to the full signed package (used as the Merkle leaf's package commitment)."""
    return sha256_hex(domain("package") + canonical_json(pkg))


def _manifest_bytes(pkg_dict: dict) -> bytes:
    body = {k: v for k, v in pkg_dict.items() if k != "signature_b64"}
    return canonical_json(body)


def _derive_key(s_trust: bytes, z_centre: bytes, z_time: bytes, salt: bytes, ctx: ReleaseContext,
                e_pub: bytes, centre_pub: bytes, time_pub: bytes) -> bytes:
    info = domain("package-key") + _lp(context_bytes(ctx), e_pub, centre_pub, time_pub)
    return hkdf_sha256(s_trust + z_centre + z_time, salt=salt, info=info)


def _aad(ctx: ReleaseContext) -> bytes:
    return domain("package-aad") + context_bytes(ctx)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- provisioning


@dataclass
class ProvisionResult:
    package: EncryptedPackage
    shares: list[tuple[int, bytes]]  # hand each to its trustee immediately, then drop

    def __repr__(self) -> str:
        return f"ProvisionResult(package_id={self.package.context.package_id}, shares=<redacted>)"


def provision_package(
    paper: DistributedPaper,
    ctx: ReleaseContext,
    centre: Centre,
    time_public: bytes,
    authority_private: bytes,
    authority_public: bytes,
) -> ProvisionResult:
    if paper.paper_id != ctx.paper_id or paper.exam_id != ctx.exam_id:
        raise CryptoError("paper does not match release context")
    if centre.centre_id != ctx.centre_id:
        raise CryptoError("centre does not match release context")
    centre_pub = b64d(centre.x25519_public_key_b64, expected_len=32, what="centre x25519")
    ed_pub = b64d(centre.ed25519_verify_key_b64, expected_len=32, what="centre ed25519")
    if not ct_equal(centre.credential_commitment, centre_credential_commitment(centre.centre_id, centre_pub, ed_pub)):
        raise CryptoError("centre credential commitment mismatch")

    s_trust = random_bytes(16)
    shares = shamir_split(s_trust)
    e_priv, e_pub = x25519_generate()
    z_centre = x25519_shared(e_priv, centre_pub)
    z_time = x25519_shared(e_priv, time_public)
    salt = random_bytes(32)
    key = _derive_key(s_trust, z_centre, z_time, salt, ctx, e_pub, centre_pub, time_public)
    plaintext = canonical_json(paper)
    nonce, ct = aes_gcm_encrypt(key, plaintext, _aad(ctx))
    # Minimise retention: drop every secret factor (best effort in Python).
    del s_trust, e_priv, z_centre, z_time, key, plaintext

    body = {
        "schema_version": ctx.schema_version,
        "context": ctx.model_dump(mode="json"),
        "algorithm": "AES-256-GCM",
        "kdf": "HKDF-SHA256",
        "ephemeral_x25519_public_b64": b64e(e_pub),
        "hkdf_salt_b64": b64e(salt),
        "nonce_b64": b64e(nonce),
        "ciphertext_b64": b64e(ct),
        "ciphertext_sha256": sha256_hex(ct),
        "trustee_share_commitments": {str(i): share_commitment(ctx, i, s) for i, s in shares},
        "time_factor_commitment": time_commitment(ctx.exam_id, ctx.release_at, time_public),
        "signer_key_id": key_id(authority_public),
        "created_at": _now(),
    }
    sig = ed25519_sign(authority_private, MANIFEST_LABEL, _manifest_bytes(body))
    pkg = EncryptedPackage.model_validate({**body, "signature_b64": b64e(sig)})
    return ProvisionResult(package=pkg, shares=shares)


# --------------------------------------------------------------------------- verification


def verify_package(pkg: EncryptedPackage, trusted_authority_public: bytes,
                   expected: ReleaseContext | None = None) -> None:
    """Verify manifest signature with an independently provisioned key (never the package's own)."""
    if pkg.signer_key_id != key_id(trusted_authority_public):
        raise CryptoError("package signed by an untrusted key")
    sig = b64d(pkg.signature_b64, expected_len=64, what="package signature")
    ed25519_verify(trusted_authority_public, MANIFEST_LABEL, _manifest_bytes(pkg.model_dump(mode="json")), sig)
    ct = b64d(pkg.ciphertext_b64, what="ciphertext")
    if not ct_equal(sha256_hex(ct), pkg.ciphertext_sha256):
        raise CryptoError("ciphertext hash mismatch")
    if expected is not None and context_bytes(expected) != context_bytes(pkg.context):
        raise CryptoError("package context does not match expected assignment")


def verify_share(pkg: EncryptedPackage, trustee_id: int, share: bytes) -> None:
    expected = pkg.trustee_share_commitments.get(str(trustee_id))
    if expected is None or len(share) != 16:
        raise CryptoError(f"share from trustee {trustee_id} rejected")
    if not ct_equal(share_commitment(pkg.context, trustee_id, share), expected):
        raise CryptoError(f"share from trustee {trustee_id} does not match signed commitment")


def verify_time_factor(pkg: EncryptedPackage, time_private: bytes) -> bytes:
    if len(time_private) != 32:
        raise CryptoError("time factor must be 32 bytes")
    if not x25519_is_canonical(time_private):
        raise CryptoError("non-canonical time factor encoding")
    time_pub = x25519_public_from_private(time_private)
    if not ct_equal(time_commitment(pkg.context.exam_id, pkg.context.release_at, time_pub), pkg.time_factor_commitment):
        raise CryptoError("time factor does not match signed commitment")
    return time_pub


def verify_token_against_package(token: ReleaseToken, pkg: EncryptedPackage) -> None:
    ctx = pkg.context
    if token.version != TOKEN_VERSION:
        raise CryptoError("unsupported token version")
    if token.flags & ~KNOWN_FLAGS:
        raise CryptoError("unknown token flags")
    if token.exam_short_id != exam_short_id(ctx.exam_id):
        raise CryptoError("token is for a different exam")
    if token.centre_index != int(ctx.centre_id[1:]):
        raise CryptoError("token is for a different centre")
    if token.paper_index != int(ctx.paper_id[1:]):
        raise CryptoError("token is for a different paper")
    if token.release_epoch != release_epoch(ctx):
        raise CryptoError("token release time mismatch")
    if token.context_tag_hex != context_tag(ctx):
        raise CryptoError("token context mismatch")


# --------------------------------------------------------------------------- decryption


def decrypt_package(
    pkg: EncryptedPackage,
    trusted_authority_public: bytes,
    centre_x25519_private: bytes,
    shares: list[tuple[int, bytes]],
    time_private: bytes | None,
    expected: ReleaseContext | None = None,
) -> DistributedPaper:
    """All three factors are mandatory. Raises CryptoError before returning any plaintext."""
    verify_package(pkg, trusted_authority_public, expected)
    if time_private is None:
        raise CryptoError("time factor missing")
    if len(shares) < 3:
        raise CryptoError("at least three trustee shares required")
    ids = [i for i, _ in shares]
    if len(set(ids)) != len(ids):
        raise CryptoError("duplicate trustee shares")
    for i, s in shares:
        verify_share(pkg, i, s)
    time_pub = verify_time_factor(pkg, time_private)
    centre_pub = x25519_public_from_private(centre_x25519_private)
    e_pub = b64d(pkg.ephemeral_x25519_public_b64, expected_len=32, what="ephemeral key")
    s_trust = shamir_combine(list(shares))
    z_centre = x25519_shared(centre_x25519_private, e_pub)
    z_time = x25519_shared(time_private, e_pub)
    salt = b64d(pkg.hkdf_salt_b64, expected_len=32, what="salt")
    key = _derive_key(s_trust, z_centre, z_time, salt, pkg.context, e_pub, centre_pub, time_pub)
    nonce = b64d(pkg.nonce_b64, expected_len=12, what="nonce")
    plaintext = aes_gcm_decrypt(key, nonce, b64d(pkg.ciphertext_b64, what="ciphertext"), _aad(pkg.context))
    paper = DistributedPaper.model_validate(json.loads(plaintext))
    if paper.paper_id != pkg.context.paper_id or paper.exam_id != pkg.context.exam_id:
        raise CryptoError("decrypted paper does not match context")
    return paper


def decrypt_with_token(pkg: EncryptedPackage, token: ReleaseToken, trusted_authority_public: bytes,
                       centre_x25519_private: bytes, expected: ReleaseContext | None = None) -> DistributedPaper:
    verify_package(pkg, trusted_authority_public, expected)
    verify_token_against_package(token, pkg)
    shares = [(s.trustee_id, bytes.fromhex(s.share_hex)) for s in token.shares]
    return decrypt_package(pkg, trusted_authority_public, centre_x25519_private, shares,
                           bytes.fromhex(token.time_factor_hex), expected)


def build_token(pkg: EncryptedPackage, shares: list[tuple[int, bytes]], time_private: bytes,
                *, offline: bool = False) -> ReleaseToken:
    """Assemble a token after verifying every component against the signed package."""
    if len(shares) != 3 or len({i for i, _ in shares}) != 3:
        raise CryptoError("token needs exactly three distinct trustee shares")
    for i, s in shares:
        verify_share(pkg, i, s)
    verify_time_factor(pkg, time_private)
    ctx = pkg.context
    return ReleaseToken(
        version=TOKEN_VERSION,
        flags=FLAG_OFFLINE if offline else 0,
        exam_short_id=exam_short_id(ctx.exam_id),
        centre_index=int(ctx.centre_id[1:]),
        paper_index=int(ctx.paper_id[1:]),
        release_epoch=release_epoch(ctx),
        context_tag_hex=context_tag(ctx),
        shares=[{"trustee_id": i, "share_hex": s.hex()} for i, s in sorted(shares)],
        time_factor_hex=time_private.hex(),
    )
