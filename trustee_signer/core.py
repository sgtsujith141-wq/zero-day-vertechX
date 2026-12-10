"""Trustee-side signing library. Runs on the trustee's OWN device; the private key never leaves it.

* Keystore: Ed25519 private key encrypted with a passphrase (scrypt N=2^15 -> AES-256-GCM), file mode 0600.
* Before signing, the release statement is checked independently against the authority-signed assignment
  commitment (authority key pinned at `init`), and optionally against the root anchored on-chain.
* Output is a standard TrusteeApproval (schema v1.2.0) that central verifies against the enrolled public key.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from backend.core.system import verify_assignment_commitment
from backend.release.trustee import APPROVAL_LABEL, approval_statement, statement_sha256
from backend.schemas.models import AssignmentCommitment, TrusteeApproval
from backend.security.primitives import (
    CryptoError, aes_gcm_decrypt, aes_gcm_encrypt, b64d, b64e, ct_equal, ed25519_generate, ed25519_sign, key_id,
    random_bytes,
)
from backend.security.secure_files import write_secret

KDF = {"n": 2**15, "r": 8, "p": 1}
FORMAT = "ghost-paper/trustee-keystore/v1"


class SignerError(Exception):
    pass


def _kek(passphrase: str, salt: bytes) -> bytes:
    if len(passphrase) < 12:
        raise SignerError("passphrase must be at least 12 characters")
    return hashlib.scrypt(passphrase.encode(), salt=salt, maxmem=64 * 1024 * 1024, dklen=32, **KDF)


@dataclass
class Keystore:
    trustee_id: int
    public: bytes
    authority_public: bytes | None
    path: Path

    @property
    def key_id(self) -> str:
        return key_id(self.public)


def init_keystore(path: Path, trustee_id: int, passphrase: str, *, authority_public_b64: str | None) -> Keystore:
    path = Path(path)
    if path.exists():
        raise SignerError(f"{path} exists; refusing to overwrite a trustee key")
    if not 1 <= trustee_id <= 5:
        raise SignerError("trustee id must be 1-5")
    priv, pub = ed25519_generate()
    salt = random_bytes(16)
    aad = f"{FORMAT}|{trustee_id}|{b64e(pub)}".encode()
    nonce, ct = aes_gcm_encrypt(_kek(passphrase, salt), priv, aad)
    write_secret(path, {"format": FORMAT, "trustee_id": trustee_id, "public_b64": b64e(pub), "key_id": key_id(pub),
                        "kdf": {"name": "scrypt", **KDF, "salt_b64": b64e(salt)},
                        "nonce_b64": b64e(nonce), "ciphertext_b64": b64e(ct),
                        "authority_public_b64": authority_public_b64}, exclusive=True)
    return load_keystore(path)


def load_keystore(path: Path) -> Keystore:
    d = json.loads(Path(path).read_text())
    if d.get("format") != FORMAT:
        raise SignerError("not a trustee keystore")
    auth = d.get("authority_public_b64")
    return Keystore(d["trustee_id"], b64d(d["public_b64"], expected_len=32),
                    b64d(auth, expected_len=32) if auth else None, Path(path))


def _private(ks: Keystore, passphrase: str) -> bytes:
    d = json.loads(ks.path.read_text())
    aad = f"{FORMAT}|{d['trustee_id']}|{d['public_b64']}".encode()
    try:
        return aes_gcm_decrypt(_kek(passphrase, b64d(d["kdf"]["salt_b64"])), b64d(d["nonce_b64"]),
                               b64d(d["ciphertext_b64"]), aad)
    except CryptoError as exc:
        raise SignerError("wrong passphrase or corrupted keystore") from exc


def check_statement(ks: Keystore, statement: dict, commitment: dict, *, onchain_root: str | None = None) -> list[str]:
    """Independent checks a trustee performs before signing. Returns human-readable confirmations."""
    if ks.authority_public is None:
        raise SignerError("no pinned authority key in the keystore; re-initialise with --authority-pub")
    try:
        c = AssignmentCommitment.model_validate(commitment)
    except ValueError as exc:  # pydantic ValidationError
        raise SignerError(f"assignment commitment is malformed: {str(exc).splitlines()[0]}") from exc
    try:
        verify_assignment_commitment(c, ks.authority_public)
    except CryptoError as exc:
        raise SignerError(f"assignment commitment NOT signed by the pinned authority key: {exc}") from exc
    checks = ["assignment commitment signature valid (pinned authority key)"]
    for k_s, k_c in (("exam_id", "exam_id"), ("merkle_root_sha256", "merkle_root_sha256"),
                     ("num_assignments", "num_assignments")):
        if statement[k_s] != getattr(c, k_c):
            raise SignerError(f"statement {k_s} does not match the signed commitment")
    checks.append("statement exam, Merkle root and assignment count match the signed commitment")
    if onchain_root is not None:
        if not ct_equal(onchain_root, c.merkle_root_sha256):
            raise SignerError("Merkle root differs from the root anchored on-chain")
        checks.append("Merkle root matches the on-chain anchor")
    return checks


def sign_approval(ks: Keystore, passphrase: str, statement: dict, *, decision: str = "approve") -> TrusteeApproval:
    if decision not in ("approve", "reject"):
        raise SignerError("decision must be approve or reject")
    priv = _private(ks, passphrase)
    st = approval_statement(statement["exam_id"], statement["merkle_root_sha256"], statement["release_at"],
                            statement["num_assignments"], ks.trustee_id, decision)
    sha = statement_sha256(st)
    sig = ed25519_sign(priv, APPROVAL_LABEL, bytes.fromhex(sha))
    del priv
    return TrusteeApproval(approval_id=f"TA-{statement['exam_id']}-{ks.trustee_id}", exam_id=statement["exam_id"],
                           trustee_id=ks.trustee_id, decision=decision, statement_sha256=sha,
                           signed_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           trustee_key_id=ks.key_id, signature_b64=b64e(sig))
