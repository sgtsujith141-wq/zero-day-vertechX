"""Multi-dimensional deterministic risk assessment for GhostBrain."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Sequence

from backend.schemas.models import LeakReport, LeakSourceClass

from .audit import AuditVerificationStatus
from .correlation import CorrelationResult
from .events import EventCategory, ProvenanceStatus, SecurityEvent

RISK_POLICY_VERSION = "risk-policy-v1.0.0"


class SeverityLevel(str, Enum):
    INFORMATIONAL = "INFORMATIONAL"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class RiskPolicyConfig:
    policy_version: str = RISK_POLICY_VERSION
    large_leak_matched_threshold: int = 20
    small_verified_pre_release_threshold: int = 5
    high_exposure_centres_threshold: int = 3


@dataclass(frozen=True)
class RiskAssessment:
    policy_version: str
    overall_severity: SeverityLevel
    content_authenticity: str
    attribution_confidence: str
    evidence_integrity: str
    disclosure_timing: str  # "verified_pre_release" | "post_release" | "unknown"
    examination_impact: str
    potential_question_exposure: int
    potential_centre_exposure: int
    incident_urgency: str
    evidence_completeness: str
    audit_integrity_risk: str
    individual_guilt_established: bool
    reasons: tuple[str, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["overall_severity"] = self.overall_severity.value
        return out


class RiskAssessor:
    """Evaluates separate risk dimensions using deterministic policy thresholds."""

    def __init__(self, config: RiskPolicyConfig | None = None) -> None:
        self.config = config or RiskPolicyConfig()

    def assess(
        self,
        *,
        events: Sequence[SecurityEvent],
        correlation: CorrelationResult,
        leak_report: LeakReport | None = None,
        exposure_dict: dict[str, Any] | None = None,
        audit_status: AuditVerificationStatus | None = None,
        verified_pre_release: bool = False,
    ) -> RiskAssessment:
        reasons: list[str] = []
        limitations: list[str] = [
            "Policy severity is a deterministic operational classification, not a calibrated probability.",
            "Assigned papers are potential exposure only; actual centre decryption/dissemination requires verified release records.",
            "Automated correlation and matching never establish individual guilt.",
        ]

        has_verified_internal = any(
            e.provenance == ProvenanceStatus.VERIFIED_INTERNAL for e in events
        )
        has_only_unverified = all(
            e.provenance == ProvenanceStatus.UNVERIFIED_EXTERNAL for e in events
        ) if events else True
        has_camera_or_device = any(
            e.category in (EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED, EventCategory.SCREEN_CAPTURE_ALERT)
            for e in events
        )
        has_verified_corroboration = any(
            e.provenance == ProvenanceStatus.VERIFIED_INTERNAL
            and e.category in {
                EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED,
                EventCategory.SCREEN_CAPTURE_ALERT,
                EventCategory.PRE_RELEASE_ACCESS_ATTEMPT,
                EventCategory.CROSS_CENTRE_ACCESS_ATTEMPT,
                EventCategory.UNUSUAL_EXPORT_ACTIVITY,
                EventCategory.WATERMARK_EVIDENCE_RECEIVED,
            }
            for e in events
        )
        has_audit_failure = any(
            e.category == EventCategory.AUDIT_INTEGRITY_FAILURE
            and e.provenance == ProvenanceStatus.VERIFIED_INTERNAL
            for e in events
        ) or (audit_status is not None and audit_status.chain_status == "chain_invalid")
        has_release_confirmed = any(
            e.category == EventCategory.RELEASE_CONFIRMED and e.provenance == ProvenanceStatus.VERIFIED_INTERNAL
            for e in events
        )

        # Disclosure timing
        if verified_pre_release:
            disclosure_timing = "verified_pre_release"
        elif has_release_confirmed:
            disclosure_timing = "post_release"
        else:
            disclosure_timing = "unknown"

        matched_q = int((exposure_dict or {}).get("matched_original_questions", 0))
        affected_centres = len((exposure_dict or {}).get("affected_centres", []))

        # Content authenticity & attribution confidence (kept separate!)
        if leak_report is None:
            content_auth = "no_leak_content"
            attr_conf = "none"
        elif leak_report.source_class == LeakSourceClass.FABRICATED:
            content_auth = "likely_fabricated"
            attr_conf = "none"
        elif matched_q >= self.config.large_leak_matched_threshold:
            content_auth = "corroborated_bank_content"
            attr_conf = "high" if leak_report.overall_confidence >= 0.7 else "uncertain"
        elif matched_q > 0:
            content_auth = "partial_bank_match"
            attr_conf = "moderate" if leak_report.overall_confidence >= 0.55 else "low"
        else:
            content_auth = "unmatched"
            attr_conf = "none"

        # Audit integrity risk
        audit_risk = "elevated_audit_invalid" if has_audit_failure else (
            "nominal" if (audit_status and audit_status.chain_status == "chain_verified") else "unverified"
        )

        # Severity policy
        severity = SeverityLevel.INFORMATIONAL
        if leak_report is not None and leak_report.source_class == LeakSourceClass.FABRICATED and not has_audit_failure:
            severity = SeverityLevel.LOW
            reasons.append("Submitted leak content appears fabricated; no bank match found.")
        elif disclosure_timing == "verified_pre_release" and matched_q >= self.config.small_verified_pre_release_threshold:
            severity = SeverityLevel.CRITICAL
            reasons.append(
                f"Verified pre-release timing with {matched_q} matched bank question(s) poses critical exam integrity risk."
            )
        elif matched_q >= self.config.large_leak_matched_threshold:
            severity = SeverityLevel.CRITICAL if affected_centres >= self.config.high_exposure_centres_threshold else SeverityLevel.HIGH
            reasons.append(
                f"Genuine leak of {matched_q} bank questions across {affected_centres} potentially exposed centre(s) "
                f"(attribution={attr_conf})."
            )
        elif matched_q > 0 and not has_verified_corroboration:
            severity = SeverityLevel.MEDIUM
            reasons.append(
                f"Partial bank match ({matched_q} items) without independent verified corroboration; requires human verification."
            )
        elif matched_q > 0:
            severity = SeverityLevel.HIGH if has_camera_or_device else SeverityLevel.MEDIUM
            reasons.append(f"Partial bank match ({matched_q} items) with independent verified security signals.")
        elif has_audit_failure:
            severity = SeverityLevel.HIGH
            reasons.append("Audit integrity failure detected; separate security risk requiring immediate verification.")
        elif has_camera_or_device:
            severity = SeverityLevel.LOW
            reasons.append("Camera/screen alert detected without leaked content; camera detection alone is not proof of photography.")
        elif has_only_unverified:
            severity = SeverityLevel.LOW
            reasons.append("Unverified external claim without corroborating internal evidence.")

        if leak_report is not None and leak_report.source_class == LeakSourceClass.INCONCLUSIVE:
            reasons.append("Attribution remains inconclusive due to overlapping sources or insufficient unique evidence.")

        evidence_integrity = "compromised_audit" if has_audit_failure else (
            "verified_internal_present" if has_verified_internal else "unverified_external_only"
        )
        completeness = "partial_missing_release_records" if not has_release_confirmed else "corroborated"
        urgency = "immediate" if severity in (SeverityLevel.CRITICAL, SeverityLevel.HIGH) else "routine"
        impact = "severe" if severity == SeverityLevel.CRITICAL else ("moderate" if severity in (SeverityLevel.HIGH, SeverityLevel.MEDIUM) else "minimal")

        return RiskAssessment(
            policy_version=self.config.policy_version,
            overall_severity=severity,
            content_authenticity=content_auth,
            attribution_confidence=attr_conf,
            evidence_integrity=evidence_integrity,
            disclosure_timing=disclosure_timing,
            examination_impact=impact,
            potential_question_exposure=matched_q,
            potential_centre_exposure=affected_centres,
            incident_urgency=urgency,
            evidence_completeness=completeness,
            audit_integrity_risk=audit_risk,
            individual_guilt_established=False,
            reasons=tuple(reasons),
            limitations=tuple(limitations),
        )
