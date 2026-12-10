"""GhostLock trustees: five independent identities with isolated share storage.

Each Trustee owns a directory containing its Ed25519 signing key, its X25519
sealing key and a SQLite store of *sealed* shares. The central release
database never holds trustee private keys or plaintext shares.

Authorisation is cryptographic: a trustee releases a share only if
  1. the request is signed by the pinned release-coordinator key,
  2. the trustee itself signed an APPROVE statement for this exam's frozen
     Merkle root and release time,
  3. the supplied package verifies under the pinned authority key and equals
     the package deposited at provisioning,
  4. the package's leaf is included in the approved root,
  5. the unsealed share matches the package's signed commitment.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from backend.integrity.merkle import verify_proof
from backend.schemas.canonical import canonical_json
from backend.schemas.models import AssignmentProof, EncryptedPackage, TrusteeApproval
from backend.security.keystore import load_or_create_agreement, load_or_create_signing
from backend.security.package import package_sha256, verify_package, verify_share
from backend.security.primitives import (
    CryptoError,
    b64d,
    b64e,
    ct_equal,
    domain,
    ed25519_sign,
    ed25519_verify,
    key_id,
    seal,
    unseal,
)

APPROVAL_LABEL = "trustee-approval"
SHARE_REQUEST_LABEL = "share-request"
SEAL_LABEL = "trustee-share"


# --------------------------------------------------------------------------- statements


def approval_statement(exam_id: str, merkle_root: str, release_at: str, num_assignments: int,
                       trustee_id: int, decision: str) -> dict:
    return {
        "domain": "ghost-paper/v1/trustee-approval",
        "exam_id": exam_id,
        "merkle_root_sha256": merkle_root,
        "release_at": release_at,
        "num_assignments": num_assignments,
        "trustee_id": trustee_id,
        "decision": decision,
    }


def statement_sha256(statement: dict) -> str:
    return hashlib.sha256(domain(APPROVAL_LABEL) + canonical_json(statement)).hexdigest()


def verify_approval(approval: TrusteeApproval, trustee_public: bytes, *, exam_id: str, merkle_root: str,
                    release_at: str, num_assignments: int) -> None:
    """Raise unless `approval` is a valid signature by this trustee over THIS exam's statement."""
    if approval.exam_id != exam_id:
        raise CryptoError("approval is for a different exam")
    if approval.trustee_key_id != key_id(trustee_public):
        raise CryptoError("approval signed by unexpected key")
    expected = statement_sha256(approval_statement(exam_id, merkle_root, release_at, num_assignments,
                                                   approval.trustee_id, approval.decision.value))
    if not ct_equal(expected, approval.statement_sha256):
        raise CryptoError("approval statement does not match frozen assignment / release context")
    ed25519_verify(trustee_public, APPROVAL_LABEL, bytes.fromhex(approval.statement_sha256),
                   b64d(approval.signature_b64, expected_len=64, what="approval signature"))


def valid_approvers(approvals: list[TrusteeApproval], trustee_publics: dict[int, bytes], *, exam_id: str,
                    merkle_root: str, release_at: str, num_assignments: int) -> set[int]:
    """Distinct trustee ids with a valid APPROVE signature (invalid/rejecting ones ignored)."""
    ok: set[int] = set()
    for a in approvals:
        pub = trustee_publics.get(a.trustee_id)
        if pub is None or a.decision.value != "approve":
            continue
        try:
            verify_approval(a, pub, exam_id=exam_id, merkle_root=merkle_root, release_at=release_at,
                            num_assignments=num_assignments)
        except CryptoError:
            continue
        ok.add(a.trustee_id)
    return ok


def share_request_bytes(exam_id: str, centre_id: str, package_id: str, trustee_id: int, nonce: str) -> bytes:
    return canonical_json({"exam_id": exam_id, "centre_id": centre_id, "package_id": package_id,
                           "trustee_id": trustee_id, "nonce": nonce})


@dataclass(frozen=True)
class ShareRequest:
    exam_id: str
    centre_id: str
    package_id: str
    trustee_id: int
    nonce: str
    signature_b64: str


def sign_share_request(coordinator_private: bytes, exam_id: str, centre_id: str, package_id: str,
                       trustee_id: int, nonce: str) -> ShareRequest:
    sig = ed25519_sign(coordinator_private, SHARE_REQUEST_LABEL,
                       share_request_bytes(exam_id, centre_id, package_id, trustee_id, nonce))
    return ShareRequest(exam_id, centre_id, package_id, trustee_id, nonce, b64e(sig))


# --------------------------------------------------------------------------- trustee


class Trustee:
    def __init__(self, trustee_id: int, storage_dir: Path, *, authority_public: bytes, coordinator_public: bytes):
        if not 1 <= trustee_id <= 5:
            raise ValueError("trustee id must be 1..5")
        self.trustee_id = trustee_id
        self.dir = Path(storage_dir)
        self.signing = load_or_create_signing(self.dir / "signing.json", f"trustee-{trustee_id}")
        self.sealing = load_or_create_agreement(self.dir / "sealing.json", f"trustee-{trustee_id}-seal")
        self._authority_public = authority_public
        self._coordinator_public = coordinator_public
        self._db = sqlite3.connect(str(self.dir / "shares.sqlite3"), check_same_thread=False)
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS shares (package_id TEXT PRIMARY KEY, exam_id TEXT NOT NULL,
                centre_id TEXT NOT NULL, package_sha256 TEXT NOT NULL, sealed_json TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS approvals (exam_id TEXT PRIMARY KEY, merkle_root TEXT NOT NULL,
                release_at TEXT NOT NULL, num_assignments INTEGER NOT NULL, decision TEXT NOT NULL);
            """
        )
        self._db.commit()

    def __repr__(self) -> str:
        return f"Trustee({self.trustee_id}, key_id={self.signing.key_id})"

    @property
    def public(self) -> bytes:
        return self.signing.public

    # -- provisioning -----------------------------------------------------
    def deposit(self, package: EncryptedPackage, sealed_share: dict[str, str]) -> None:
        verify_package(package, self._authority_public)
        if self.trustee_id and str(self.trustee_id) not in package.trustee_share_commitments:
            raise CryptoError("package has no commitment for this trustee")
        pid = package.context.package_id
        psha = package_sha256(package)
        row = self._db.execute("SELECT package_sha256 FROM shares WHERE package_id=?", (pid,)).fetchone()
        if row is not None:
            if row[0] != psha:
                raise CryptoError("refusing to replace an existing deposited share")
            return
        # Check the sealed share actually matches the signed commitment before accepting it.
        share = unseal(self.sealing.private, SEAL_LABEL, sealed_share, aad=pid.encode())
        verify_share(package, self.trustee_id, share)
        del share
        self._db.execute("INSERT INTO shares VALUES (?,?,?,?,?)",
                         (pid, package.context.exam_id, package.context.centre_id, psha, json.dumps(sealed_share)))
        self._db.commit()

    # -- approval ---------------------------------------------------------
    def approve(self, exam_id: str, merkle_root: str, release_at: str, num_assignments: int, *,
                approve: bool = True, approval_id: str | None = None, signed_at: str) -> TrusteeApproval:
        decision = "approve" if approve else "reject"
        existing = self._db.execute("SELECT merkle_root, release_at, decision FROM approvals WHERE exam_id=?",
                                    (exam_id,)).fetchone()
        if existing and (existing[0] != merkle_root or existing[1] != release_at or existing[2] != decision):
            raise CryptoError("trustee already signed a different statement for this exam")
        st = approval_statement(exam_id, merkle_root, release_at, num_assignments, self.trustee_id, decision)
        sha = statement_sha256(st)
        sig = ed25519_sign(self.signing.private, APPROVAL_LABEL, bytes.fromhex(sha))
        if not existing:
            self._db.execute("INSERT INTO approvals VALUES (?,?,?,?,?)",
                             (exam_id, merkle_root, release_at, num_assignments, decision))
            self._db.commit()
        return TrusteeApproval(
            approval_id=approval_id or f"TA-{exam_id}-{self.trustee_id}",
            exam_id=exam_id,
            trustee_id=self.trustee_id,
            decision=decision,
            statement_sha256=sha,
            signed_at=signed_at,
            trustee_key_id=self.signing.key_id,
            signature_b64=b64e(sig),
        )

    def record_external_approval(self, approval: TrusteeApproval, approval_public: bytes, *, merkle_root: str,
                                 release_at: str, num_assignments: int) -> None:
        """Approval signed on the trustee's OWN device (external key). The custody store verifies the signature
        itself against the enrolled public key before it will ever release a share for this exam."""
        if approval.trustee_id != self.trustee_id:
            raise CryptoError("approval is for another trustee")
        verify_approval(approval, approval_public, exam_id=approval.exam_id, merkle_root=merkle_root,
                        release_at=release_at, num_assignments=num_assignments)
        decision = approval.decision.value
        existing = self._db.execute("SELECT merkle_root, release_at, decision FROM approvals WHERE exam_id=?",
                                    (approval.exam_id,)).fetchone()
        if existing:
            if (existing[0], existing[1], existing[2]) != (merkle_root, release_at, decision):
                raise CryptoError("trustee already recorded a different statement for this exam")
            return
        self._db.execute("INSERT INTO approvals VALUES (?,?,?,?,?)",
                         (approval.exam_id, merkle_root, release_at, num_assignments, decision))
        self._db.commit()

    # -- release ----------------------------------------------------------
    def release_share(self, request: ShareRequest, package: EncryptedPackage, proof: AssignmentProof) -> bytes:
        if request.trustee_id != self.trustee_id:
            raise CryptoError("request addressed to another trustee")
        ed25519_verify(self._coordinator_public, SHARE_REQUEST_LABEL,
                       share_request_bytes(request.exam_id, request.centre_id, request.package_id,
                                           request.trustee_id, request.nonce),
                       b64d(request.signature_b64, expected_len=64, what="request signature"))
        appr = self._db.execute("SELECT merkle_root, release_at, decision FROM approvals WHERE exam_id=?",
                                (request.exam_id,)).fetchone()
        if appr is None or appr[2] != "approve":
            raise CryptoError("trustee has not approved this exam")
        ctx = package.context
        if (ctx.exam_id, ctx.centre_id, ctx.package_id) != (request.exam_id, request.centre_id, request.package_id):
            raise CryptoError("request does not match package context")
        if ctx.release_at != appr[1]:
            raise CryptoError("package release time differs from approved release time")
        verify_package(package, self._authority_public)
        row = self._db.execute("SELECT package_sha256, sealed_json FROM shares WHERE package_id=?",
                               (ctx.package_id,)).fetchone()
        if row is None:
            raise CryptoError("no share deposited for this package")
        psha = package_sha256(package)
        if not ct_equal(row[0], psha):
            raise CryptoError("package differs from the one deposited at provisioning")
        if proof.leaf.centre_id != ctx.centre_id or not ct_equal(proof.leaf.package_sha256, psha):
            raise CryptoError("assignment proof does not cover this package")
        if not verify_proof(proof, appr[0]):
            raise CryptoError("package is not in the approved frozen assignment root")
        share = unseal(self.sealing.private, SEAL_LABEL, json.loads(row[1]), aad=ctx.package_id.encode())
        verify_share(package, self.trustee_id, share)
        return share


def seal_share_for(trustee_sealing_public: bytes, package_id: str, share: bytes) -> dict[str, str]:
    return seal(trustee_sealing_public, SEAL_LABEL, share, aad=package_id.encode())
