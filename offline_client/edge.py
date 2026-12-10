"""GhostEdge: local verification and release at the centre. NO network access.

Everything needed is preloaded in the bundle (package, signed root, Merkle proof,
authority public key, signed roster) plus the centre's own credential file.
At T only the compact token (<=200 B, Base64) arrives by SMS / QR / manual entry.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from backend.core.system import ROSTER_LABEL, verify_assignment_commitment
from backend.integrity.merkle import verify_proof
from backend.schemas.canonical import canonical_json
from backend.schemas.models import AssignmentCommitment, AssignmentProof, DistributedPaper, EncryptedPackage, ReleaseToken
from backend.schemas.token_codec import TOKEN_B64_LEN, TOKEN_RAW_LEN, decode_token
from backend.security.package import decrypt_with_token, package_sha256, verify_package
from backend.security.primitives import CryptoError, b64d, ct_equal, ed25519_verify

MAX_PAYLOAD_BYTES = 200
_B64_RE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")


class EdgeError(Exception):
    pass


@dataclass
class CentreCredential:
    centre_id: str
    x25519_private: bytes
    ed25519_private: bytes

    def __repr__(self) -> str:
        return f"CentreCredential({self.centre_id}, <redacted>)"

    @classmethod
    def load(cls, path: Path) -> "CentreCredential":
        d = json.loads(Path(path).read_text())
        return cls(d["centre_id"], b64d(d["x25519_private_b64"], expected_len=32),
                   b64d(d["ed25519_private_b64"], expected_len=32))


@dataclass
class VerifiedBundle:
    exam_id: str
    centre_id: str
    package: EncryptedPackage
    proof: AssignmentProof
    commitment: AssignmentCommitment
    authority_public: bytes
    roster: list[dict]


def verify_bundle(bundle: dict, *, pinned_authority_public: bytes | None = None) -> VerifiedBundle:
    """Offline checks: package signature, signed root, inclusion proof, leaf<->package binding, roster signature."""
    if bundle.get("format") != "ghost-paper/centre-bundle/v1":
        raise EdgeError("unknown bundle format")
    auth = b64d(bundle["trust_anchors"]["authority_public_b64"], expected_len=32)
    if pinned_authority_public is not None and not ct_equal(auth, pinned_authority_public):
        raise EdgeError("bundle authority key differs from the independently provisioned key")
    pkg = EncryptedPackage.model_validate(bundle["package"])
    proof = AssignmentProof.model_validate(bundle["assignment_proof"])
    root = AssignmentCommitment.model_validate(bundle["assignment_commitment"])
    try:
        verify_package(pkg, auth)
        verify_assignment_commitment(root, auth)
    except CryptoError as exc:
        raise EdgeError(f"signature check failed: {exc}") from exc
    exam_id, centre_id = bundle["exam_id"], bundle["centre_id"]
    ctx = pkg.context
    if (ctx.exam_id, ctx.centre_id) != (exam_id, centre_id) or root.exam_id != exam_id:
        raise EdgeError("bundle components are for a different exam/centre")
    if proof.leaf.centre_id != centre_id or proof.leaf.release_at != ctx.release_at:
        raise EdgeError("assignment leaf does not match this centre/release time")
    if not ct_equal(proof.leaf.package_sha256, package_sha256(pkg)):
        raise EdgeError("assignment leaf does not commit to this package")
    if not verify_proof(proof, root.merkle_root_sha256):
        raise EdgeError("Merkle inclusion proof does not reproduce the signed root")
    roster_body = canonical_json({"exam_id": exam_id, "centre_id": centre_id, "roster": bundle["roster"]})
    try:
        ed25519_verify(auth, ROSTER_LABEL, roster_body, b64d(bundle["roster_signature_b64"], expected_len=64))
    except CryptoError as exc:
        raise EdgeError("candidate roster signature invalid") from exc
    return VerifiedBundle(exam_id, centre_id, pkg, proof, root, auth, bundle["roster"])


def parse_token_text(text: str) -> ReleaseToken:
    """Strict: exact Base64 alphabet, exact length, no whitespace inside, canonical encoding."""
    payload = text.strip()
    if len(payload.encode("ascii", "replace")) > MAX_PAYLOAD_BYTES:
        raise EdgeError("payload exceeds 200 bytes")
    if len(payload) != TOKEN_B64_LEN or not _B64_RE.match(payload):
        raise EdgeError("malformed token encoding")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise EdgeError("malformed token encoding") from exc
    if len(raw) != TOKEN_RAW_LEN or base64.b64encode(raw).decode() != payload:
        raise EdgeError("non-canonical token encoding")
    try:
        return decode_token(raw)
    except ValueError as exc:  # pydantic validation of header/share fields
        raise EdgeError("malformed token fields") from exc


def release_locally(vb: VerifiedBundle, credential: CentreCredential, token_text: str, *,
                    channel: str = "offline") -> DistributedPaper:
    """channel='offline' accepts only tokens carrying the offline flag; 'online' only flag 0.
    (The flag is channel metadata, not a security boundary; enforcing it rejects mislabelled tokens.)"""
    from backend.security.package import FLAG_OFFLINE

    if credential.centre_id != vb.centre_id:
        raise EdgeError("credential belongs to another centre")
    token = parse_token_text(token_text)
    expected = FLAG_OFFLINE if channel == "offline" else 0
    if token.flags != expected:
        raise EdgeError(f"token flags not valid for {channel} release")
    try:
        return decrypt_with_token(vb.package, token, vb.authority_public, credential.x25519_private,
                                  expected=vb.package.context)
    except CryptoError as exc:
        raise EdgeError(f"release rejected: {exc}") from exc


def token_fingerprint(token_text: str) -> str:
    """Safe identifier for logs (never log the token itself)."""
    return hashlib.sha256(token_text.strip().encode()).hexdigest()[:12]


def create_credential(centre_id: str, path: Path, *, name: str | None = None, region: str = "Region-SIM",
                      offline: bool = False):
    """Centre-side key generation. The private file stays at the centre; only the returned
    public Centre record is sent to the central authority for registration."""
    import os

    from backend.schemas.models import Centre
    from backend.security.package import centre_credential_commitment
    from backend.security.primitives import b64e, ed25519_generate, x25519_generate

    xs, xp = x25519_generate()
    es, ep = ed25519_generate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump({"centre_id": centre_id, "x25519_private_b64": b64e(xs), "ed25519_private_b64": b64e(es)}, fh)
    return Centre(centre_id=centre_id, name=name or f"Synthetic Centre {centre_id}", region=region,
                  connectivity_at_release="offline" if offline else "online",
                  x25519_public_key_b64=b64e(xp), ed25519_verify_key_b64=b64e(ep),
                  credential_commitment=centre_credential_commitment(centre_id, xp, ep))
