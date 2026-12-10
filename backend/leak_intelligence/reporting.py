"""Forensic report generation, serialization, and centre-safe redaction."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Any, Sequence

from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import LeakItemMatch, LeakItemMatchType, LeakReport, LeakSubmission, ScoreKind

from .attribution import AttributionOutcome
from .exposure import ExposureReport
from .fingerprints import FingerprintAssessment
from .matching import DetailedItemMatch
from .normalization import contradicts_bank
from .uncertainty import SOURCE_SCORE_METHOD

ALGORITHM_VERSION = "ghosttrace-v1.0.0"


@dataclass(frozen=True)
class ForensicEvidenceBundle:
    """Authorized central-only internal forensic artifact."""

    report_id: str
    leak_id: str
    exam_id: str
    algorithm_version: str
    original_evidence_sha256: str
    source_class: str
    overall_confidence: float
    # schema v1.2.0 (D046): every score in the bundle is an uncalibrated heuristic ranking score
    score_kind: str
    calibration_status: str
    unknown_source_heuristic_score: float
    fabricated_source_heuristic_score: float
    source_score_method: str
    supporting_evidence: tuple[str, ...]
    conflicting_evidence: tuple[str, ...]
    competing_explanations: tuple[str, ...]
    limitations: tuple[str, ...]
    fingerprints: dict[str, Any]
    exposure: dict[str, Any]
    detailed_matches: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def format_text_summary(self) -> str:
        lines = [
            f"GhostTrace Forensic Report ({self.report_id}) | Exam: {self.exam_id} | Leak: {self.leak_id}",
            f"Algorithm: {self.algorithm_version} | Evidence SHA-256: {self.original_evidence_sha256}",
            f"Classification: {self.source_class} (overall_confidence={self.overall_confidence:.3f}; "
            f"scores are {self.score_kind}, {self.calibration_status})",
            f"Supporting: {'; '.join(self.supporting_evidence) or 'None'}",
            f"Conflicting: {'; '.join(self.conflicting_evidence) or 'None'}",
            f"Competing explanations: {'; '.join(self.competing_explanations) or 'None'}",
            f"Exposed selected papers: {len(self.exposure.get('exposed_selected_papers', []))}, "
            f"Affected centres (potential): {len(self.exposure.get('affected_centres', []))}",
            f"Limitations: {'; '.join(self.limitations)}",
        ]
        return "\n".join(lines)


def _altered(m: DetailedItemMatch) -> bool:
    return contradicts_bank(m.meaningful_changes) and m.match_type in (LeakItemMatchType.EXACT, LeakItemMatchType.EDITED)


def _public_match(m: DetailedItemMatch) -> LeakItemMatch:
    """Contract projection. An item whose value/negation/operator differs from its nearest bank question is NOT
    that question: it is published as a likely decoy with no question id (D048). The nearest question and the
    detected changes stay in the vaulted ForensicEvidenceBundle for authorised investigators."""
    c = m.to_contract()
    if _altered(m):
        return c.model_copy(update={"match_type": LeakItemMatchType.DECOY, "question_id": None})
    return c


def report_id_for(leak_id: str) -> str:
    """Deterministic, collision-resistant report id (<= 64 chars). Short ids stay readable; long ids are
    hashed instead of truncated (truncation made distinct leaks sharing a 61-char prefix collide)."""
    rid = f"LR-{leak_id}"
    if len(rid) <= 64:
        return rid
    return "LR-H-" + hashlib.sha256(leak_id.encode("utf-8")).hexdigest()[:40]


def build_leak_report(
    *,
    leak: LeakSubmission,
    evidence_sha256: str,
    detailed_matches: Sequence[DetailedItemMatch],
    attribution: AttributionOutcome,
    exposure: ExposureReport,
    fingerprints: FingerprintAssessment,
    generated_at: str | None = None,
) -> tuple[LeakReport, ForensicEvidenceBundle]:
    """Assemble a contract-valid LeakReport and internal ForensicEvidenceBundle."""
    contract_matches = [_public_match(m) for m in detailed_matches]
    unique_items = [m for m in detailed_matches if m.duplicate_of_index is None]
    decoy_count = sum(1 for m in unique_items if m.match_type == LeakItemMatchType.DECOY or _altered(m))
    decoy_frac = round(decoy_count / max(len(unique_items), 1), 6)

    ts = generated_at or leak.received_at
    report_id = report_id_for(leak.leak_id)

    # Deterministic evidence hash over canonical summary + original evidence hash
    evidence_payload = {
        "original_evidence_sha256": evidence_sha256,
        "exam_id": leak.exam_id,
        "leak_id": leak.leak_id,
        "source_class": attribution.source_class.value,
        "item_matches": [m.model_dump(mode="json") for m in contract_matches],
        "paper_attributions": [p.model_dump(mode="json") for p in attribution.paper_attributions],
    }
    computed_evidence_sha = canonical_sha256(evidence_payload)

    report = LeakReport(
        report_id=report_id,
        leak_id=leak.leak_id,
        exam_id=leak.exam_id,
        generated_at=ts,
        num_items=len(leak.items),
        item_matches=contract_matches,
        estimated_decoy_fraction=decoy_frac,
        source_class=attribution.source_class,
        paper_attributions=list(attribution.paper_attributions),
        setter_attributions=list(attribution.setter_attributions),
        overall_confidence=attribution.overall_confidence,
        method=ALGORITHM_VERSION,
        score_kind=ScoreKind.HEURISTIC_SCORE,
        limitations=list(attribution.limitations),
        evidence_sha256=computed_evidence_sha,
    )

    bundle = ForensicEvidenceBundle(
        report_id=report_id,
        leak_id=leak.leak_id,
        exam_id=leak.exam_id,
        algorithm_version=ALGORITHM_VERSION,
        original_evidence_sha256=evidence_sha256,
        source_class=attribution.source_class.value,
        overall_confidence=attribution.overall_confidence,
        score_kind=ScoreKind.HEURISTIC_SCORE.value,
        calibration_status="uncalibrated",
        unknown_source_heuristic_score=attribution.unknown_source_score,
        fabricated_source_heuristic_score=attribution.fabricated_source_score,
        source_score_method=SOURCE_SCORE_METHOD,
        supporting_evidence=attribution.supporting_evidence,
        conflicting_evidence=attribution.conflicting_evidence,
        competing_explanations=attribution.competing_explanations,
        limitations=attribution.limitations,
        fingerprints=asdict(fingerprints),
        exposure=asdict(exposure),
        detailed_matches=[
            {
                "item_index": m.item_index,
                "match_type": m.match_type.value,
                "question_id": m.question_id,
                "similarity": round(m.similarity, 6),
                "estimated_word_edit_fraction": m.estimated_word_edit_fraction,
                "meaningful_changes": list(m.meaningful_changes),
                "duplicate_of_index": m.duplicate_of_index,
                "ambiguous_candidates": [c.question_id for c in m.ambiguous_candidates],
            }
            for m in detailed_matches
        ],
    )
    return report, bundle


def redact_for_centre(report: LeakReport) -> dict[str, Any]:
    """Return a centre-safe summary with all CENTRAL-ONLY setter/candidate data removed."""
    return {
        "report_id": report.report_id,
        "leak_id": report.leak_id,
        "exam_id": report.exam_id,
        "generated_at": report.generated_at,
        "num_items": report.num_items,
        "estimated_decoy_fraction": report.estimated_decoy_fraction,
        "source_class": report.source_class.value,
        "overall_confidence": report.overall_confidence,
        "evidence_sha256": report.evidence_sha256,
        "limitations": list(report.limitations),
    }
