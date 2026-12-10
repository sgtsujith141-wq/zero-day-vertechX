"""Module interfaces (typing.Protocol). Contract v1.2.0.

These live in backend/core (Member 1) so that each owner can implement them in
their own package without editing anyone else's code. Member 1 wires
implementations into the API during integration (docs/INTEGRATION.md); until
then the corresponding endpoints do not exist.

Rules:
  * Only shared models from backend.schemas cross module boundaries.
  * Implementations must be deterministic given a seed (reproducible demos).
  * Never return CENTRAL-ONLY data through a centre-facing method.
"""

from __future__ import annotations

from typing import Protocol, Sequence, runtime_checkable

from backend.schemas.models import (
    AssignmentCommitment,
    AuditEvent,
    Centre,
    CentreAssignment,
    ComplianceResult,
    DistributedPaper,
    EncryptedPackage,
    FairnessReport,
    LeakReport,
    LeakSubmission,
    Paper,
    Question,
    ReleaseContext,
    ReleaseToken,
    TrusteeApproval,
)

# --------------------------------------------------------------------------
# Member 2 — backend/paper_engine
# --------------------------------------------------------------------------


@runtime_checkable
class PaperGenerator(Protocol):
    def generate(self, bank: Sequence[Question], num_papers: int, seed: int) -> list[Paper]:
        """Return num_papers (1500) papers: 90 unique Qs, 9/topic, <=6/setter,
        balanced difficulty, controlled overlap/exposure."""
        ...

    def render(self, paper: Paper, bank: Sequence[Question]) -> DistributedPaper:
        """Strip protected metadata; produce the distributable plaintext."""
        ...


@runtime_checkable
class FairnessVerifier(Protocol):
    def verify(self, papers: Sequence[Paper], bank: Sequence[Question], report_id: str) -> FairnessReport:
        """Independently recompute composition + Rasch expected scores at
        theta in {-1,0,+1}; passed iff spread <= 0.5 at each level and all
        composition constraints hold."""
        ...


# --------------------------------------------------------------------------
# Member 1 — selection, security, release, integrity
# --------------------------------------------------------------------------


@runtime_checkable
class CentreSelector(Protocol):
    def commit_and_select(
        self, exam_id: str, centres: Sequence[Centre], papers: Sequence[Paper], seed_commitment: str
    ) -> list[CentreAssignment]:
        """Allocate 3 candidates per centre, commit, blindly select 1, freeze."""
        ...


@runtime_checkable
class PackageEncryptor(Protocol):
    def encrypt(self, paper: DistributedPaper, context: ReleaseContext, centre: Centre) -> EncryptedPackage:
        """AES-256-GCM under K = HKDF(S_trust || DH(e, centre) || DH(e, time_T)),
        info/AAD = canonical ReleaseContext. See docs/ARCHITECTURE.md §4."""
        ...

    def decrypt(self, package: EncryptedPackage, token: ReleaseToken, centre_credential: bytes) -> DistributedPaper:
        """Verify every token component against signed commitments, rebuild
        the key, decrypt. Raises on any mismatch; never partially decrypts."""
        ...


@runtime_checkable
class TrusteeApprovalService(Protocol):
    def submit(self, approval: TrusteeApproval) -> None: ...

    def approvals(self, exam_id: str) -> list[TrusteeApproval]: ...

    def quorum_reached(self, exam_id: str) -> bool:
        """True iff >= 3 distinct valid trustee approvals and signatures verify."""
        ...


@runtime_checkable
class TimeReleaseService(Protocol):
    def commitment(self, exam_id: str, release_at: str) -> str:
        """SHA-256 of the X25519 epoch public key for T (published before T)."""
        ...

    def reveal(self, exam_id: str, release_at: str) -> bytes:
        """32-byte X25519 epoch private key for T. MUST refuse before T by the
        service's own trusted clock."""
        ...


@runtime_checkable
class OnlineReleaseService(Protocol):
    def release(self, exam_id: str, centre_id: str) -> ReleaseToken:
        """Online path: requires quorum + time factor; returns token for centre."""
        ...


@runtime_checkable
class OfflineReleaseService(Protocol):
    def issue_token(self, exam_id: str, centre_id: str) -> str:
        """Offline path: Base64 compact token (<=200 bytes) for SMS/QR."""
        ...


@runtime_checkable
class AssignmentIntegrityService(Protocol):
    def freeze(self, assignments: Sequence[CentreAssignment]) -> AssignmentCommitment: ...

    def prove(self, exam_id: str, centre_id: str) -> list[str]:
        """Merkle inclusion proof (sibling hashes, hex) for one assignment."""
        ...

    def verify(self, commitment: AssignmentCommitment, assignment: CentreAssignment, proof: list[str]) -> bool: ...


@runtime_checkable
class AuditLog(Protocol):
    def append(self, event: AuditEvent) -> AuditEvent: ...

    def verify_chain(self, exam_id: str) -> bool: ...


# --------------------------------------------------------------------------
# Member 3 — backend/leak_intelligence
# --------------------------------------------------------------------------


@runtime_checkable
class ForensicInvestigator(Protocol):
    def investigate(
        self,
        leak: LeakSubmission,
        bank: Sequence[Question],
        papers: Sequence[Paper],
        assignments: Sequence[CentreAssignment],
    ) -> LeakReport:
        """Match items (<=10% word edits, <=20% decoys), attribute to <=3
        papers / setters with explicit score_kind (heuristic_score or calibrated_posterior, D046)."""
        ...


# --------------------------------------------------------------------------
# Member 1 — aggregation for Member 4's dashboard
# --------------------------------------------------------------------------


@runtime_checkable
class DashboardService(Protocol):
    def summary(self, exam_id: str) -> dict:
        """Read-only aggregate for the frontend (no CENTRAL-ONLY content)."""
        ...


@runtime_checkable
class ComplianceService(Protocol):
    def run(self, exam_id: str) -> ComplianceResult:
        """Evaluate every requirement R01..R28 from docs/TESTING.md."""
        ...
