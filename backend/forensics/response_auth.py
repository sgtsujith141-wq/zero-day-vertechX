"""M1 security adapters for M3 GhostResponse (D044). M1 owns authentication and cryptography; M3 owns policy.

* ``authenticated_caller(role, caller_id)`` builds M3's ``CallerContext`` ONLY from an identity M1 has already
  authenticated (API bearer role). Never from request bodies or headers supplied by the caller.
* ``Ed25519ApprovalVerifier`` implements M3's ``ApprovalVerifier`` protocol: ``proof_token`` must be a Base64
  Ed25519 signature, domain-separated, over the canonical JSON of every other approval field, by the key
  REGISTERED for ``approver_id`` with the SAME ``approver_role``. Unknown approver, role mismatch, bad or
  missing signature, issued in the future, expired, or an over-long validity window -> rejected.
  Binding (incident/action/targets/versions), separation of duties and replay are then enforced by M3's gateway.
* Execution: no M1 execution adapter is provided; M3's ``FailClosedExecutionAdapter`` stays in force.
  GhostResponse remains advisory.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from backend.schemas.canonical import canonical_json
from backend.security.primitives import CryptoError, b64d, b64e, ed25519_sign, ed25519_verify

APPROVAL_LABEL = "ghostresponse-approval/v1"
MAX_VALIDITY = timedelta(hours=24)
CLOCK_SKEW = timedelta(minutes=2)

# M1-authenticated API role -> event categories that caller may submit to GhostBrain (least privilege)
_ROLE_CATEGORIES = {
    "investigator": {"suspected_leak_received", "public_leak_reported", "anonymous_tip_received",
                     "watermark_evidence_received", "forensic_analysis_completed"},
    "admin": {"suspected_leak_received", "public_leak_reported", "anonymous_tip_received",
              "pre_release_access_attempt", "authorization_failure", "cross_centre_access_attempt",
              "unusual_export_activity", "audit_integrity_failure", "release_confirmed"},
}


def authenticated_caller(role: str, caller_id: str):
    """CallerContext for a caller M1 authenticated. Unknown roles are refused (no default privileges)."""
    from backend.leak_intelligence.brain.events import CallerContext, EventCategory, ProvenanceStatus
    if role not in _ROLE_CATEGORIES:
        raise PermissionError(f"role {role!r} may not act as a GhostBrain caller")
    return CallerContext(caller_id=caller_id, provenance=ProvenanceStatus.VERIFIED_INTERNAL, authenticated=True,
                         allowed_categories=frozenset(EventCategory(c) for c in _ROLE_CATEGORIES[role]))


def _signed_bytes(approval_fields: dict) -> bytes:
    body = {k: v for k, v in approval_fields.items() if k != "proof_token"}
    body["target_refs"] = list(body.get("target_refs", ()))
    return canonical_json(body)


def sign_approval(approval_fields: dict, private_raw: bytes) -> str:
    """For the approver's own tooling (and tests): returns the proof_token to place in the ApprovalToken."""
    return b64e(ed25519_sign(private_raw, APPROVAL_LABEL, _signed_bytes(approval_fields)))


def _utc(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class RegisteredApprover:
    approver_id: str
    role: str
    public_key: bytes


class Ed25519ApprovalVerifier:
    def __init__(self, approvers: list[RegisteredApprover], *, clock=lambda: datetime.now(timezone.utc)):
        ids = [a.approver_id for a in approvers]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate approver_id in registry")
        if any(len(a.public_key) != 32 for a in approvers):
            raise ValueError("approver keys must be raw 32-byte Ed25519 public keys")
        self._approvers = {a.approver_id: a for a in approvers}
        self._clock = clock

    @classmethod
    def from_system(cls, system, extra: list[RegisteredApprover] = ()) -> "Ed25519ApprovalVerifier":
        """Trustees' existing M1 signing identities are registered with role 'trustee'; other approvers
        (e.g. exam authority officers) must be registered explicitly with their own keys."""
        regs = [RegisteredApprover(f"T{i}", "trustee", t.signing.public) for i, t in sorted(system.trustees.items())]
        return cls(regs + list(extra))

    def verify(self, approval) -> tuple[bool, str]:
        reg = self._approvers.get(approval.approver_id)
        if reg is None:
            return False, "Approver is not registered with M1."
        if reg.role != approval.approver_role:
            return False, "Approver role does not match the registered role."
        try:
            ed25519_verify(reg.public_key, APPROVAL_LABEL, _signed_bytes(approval.model_dump(mode="json")),
                           b64d(approval.proof_token))
        except (CryptoError, ValueError):
            return False, "Approval signature is invalid."
        try:
            issued, expires = _utc(approval.issued_at), _utc(approval.expires_at)
        except ValueError:
            return False, "Approval timestamps are malformed."
        now = self._clock()
        if issued > now + CLOCK_SKEW:
            return False, "Approval issued in the future."
        if expires <= now:
            return False, "Approval has expired."
        if expires - issued > MAX_VALIDITY:
            return False, "Approval validity window exceeds the maximum."
        return True, "ed25519_approval_verified"
