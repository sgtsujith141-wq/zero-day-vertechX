"""Explainable security signal correlation engine for GhostBrain."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from backend.schemas.models import LeakReport

from .events import EventCategory, ProvenanceStatus, SecurityEvent


class EvidenceStrengthClass(str, Enum):
    DIRECT_AUTHENTICATED = "direct_authenticated"
    CONTENT_SIMILARITY = "content_similarity"
    CIRCUMSTANTIAL = "circumstantial"
    UNVERIFIED_CLAIM = "unverified_claim"
    CONFLICTING = "conflicting"
    MISSING = "missing"


@dataclass(frozen=True)
class CorrelationSignal:
    signal_id: str
    strength_class: EvidenceStrengthClass
    reason: str
    event_ids: tuple[str, ...]
    centre_id: str | None = None
    paper_id: str | None = None


@dataclass(frozen=True)
class CorrelationResult:
    exam_id: str
    signals: tuple[CorrelationSignal, ...]
    competing_hypotheses: tuple[str, ...]
    conflicting_findings: tuple[str, ...]
    missing_evidence: tuple[str, ...]
    individual_guilt_established: bool = False  # Always False in automated correlation


class CorrelationEngine:
    """Correlates same-exam security events with GhostTrace forensic findings."""

    def correlate(
        self,
        exam_id: str,
        events: Sequence[SecurityEvent],
        leak_report: LeakReport | None = None,
        *,
        audit_chain_status: str = "verification_unavailable",
    ) -> CorrelationResult:
        # Strict exam-scope isolation: ignore events from other exams
        scoped = [e for e in events if e.exam_id == exam_id]
        cross_exam = [e for e in events if e.exam_id != exam_id]

        signals: list[CorrelationSignal] = []
        conflicts: list[str] = []
        missing: list[str] = []
        hypotheses: list[str] = []

        if cross_exam:
            conflicts.append(
                f"Ignored {len(cross_exam)} event(s) from different exam_id(s); cross-exam merging is disallowed."
            )

        # Deduplicate dependent/identical event IDs and content hashes
        seen_keys: set[tuple[str, str | None]] = set()
        unique_events: list[SecurityEvent] = []
        for ev in scoped:
            key = (ev.category.value, ev.evidence_sha256 or ev.source_event_id)
            if key not in seen_keys:
                seen_keys.add(key)
                unique_events.append(ev)

        attributed_centres: set[str] = set()
        attributed_papers: set[str] = set()
        if leak_report is not None:
            for pa in leak_report.paper_attributions:
                attributed_papers.add(pa.paper_id)
                attributed_centres.update(pa.centre_ids)
            signals.append(
                CorrelationSignal(
                    signal_id="SIG-GHOSTTRACE",
                    strength_class=EvidenceStrengthClass.CONTENT_SIMILARITY,
                    reason=(
                        f"GhostTrace matched {leak_report.num_items} submitted items "
                        f"(source_class={leak_report.source_class.value}, confidence={leak_report.overall_confidence:.3f})."
                    ),
                    event_ids=tuple(e.event_id for e in unique_events if e.category == EventCategory.SUSPECTED_LEAK_RECEIVED),
                )
            )
            hypotheses.append(
                f"Content similarity hypothesis: {leak_report.source_class.value} "
                f"(papers={sorted(attributed_papers) or ['none']})."
            )
        else:
            missing.append("No GhostTrace LeakReport available yet.")

        # Evaluate each unique security event
        has_release_event = False
        for ev in unique_events:
            if ev.provenance == ProvenanceStatus.UNVERIFIED_EXTERNAL:
                signals.append(
                    CorrelationSignal(
                        signal_id=f"SIG-{ev.event_id}",
                        strength_class=EvidenceStrengthClass.UNVERIFIED_CLAIM,
                        reason=f"Unverified external {ev.category.value} report from {ev.source_component}; cannot establish timing or origin alone.",
                        event_ids=(ev.event_id,),
                        centre_id=ev.centre_id,
                        paper_id=ev.paper_id,
                    )
                )
                continue

            if ev.category == EventCategory.RELEASE_CONFIRMED:
                if ev.provenance != ProvenanceStatus.VERIFIED_INTERNAL:
                    signals.append(
                        CorrelationSignal(
                            signal_id=f"SIG-{ev.event_id}",
                            strength_class=EvidenceStrengthClass.UNVERIFIED_CLAIM,
                            reason="Unverified or simulated release confirmation; M1 verification is required to establish disclosure timing.",
                            event_ids=(ev.event_id,),
                            centre_id=ev.centre_id,
                            paper_id=ev.paper_id,
                        )
                    )
                    continue
                has_release_event = True
                signals.append(
                    CorrelationSignal(
                        signal_id=f"SIG-{ev.event_id}",
                        strength_class=EvidenceStrengthClass.DIRECT_AUTHENTICATED,
                        reason=f"M1-verified {ev.category.value} from {ev.source_component}; this establishes a release record, not leak origin.",
                        event_ids=(ev.event_id,),
                        centre_id=ev.centre_id,
                        paper_id=ev.paper_id,
                    )
                )
            elif ev.category == EventCategory.RELEASE_TOKEN_ISSUED:
                signals.append(
                    CorrelationSignal(
                        signal_id=f"SIG-{ev.event_id}",
                        strength_class=EvidenceStrengthClass.CIRCUMSTANTIAL,
                        reason="A release token was issued; token issuance alone does not confirm decryption or disclosure.",
                        event_ids=(ev.event_id,),
                        centre_id=ev.centre_id,
                        paper_id=ev.paper_id,
                    )
                )
            elif ev.category == EventCategory.DECRYPTION_UNCONFIRMED:
                signals.append(
                    CorrelationSignal(
                        signal_id=f"SIG-{ev.event_id}",
                        strength_class=EvidenceStrengthClass.CONFLICTING,
                        reason="A decryption event was not confirmed by M1 release verification; no disclosure is inferred.",
                        event_ids=(ev.event_id,),
                        centre_id=ev.centre_id,
                        paper_id=ev.paper_id,
                    )
                )
            elif ev.category in (EventCategory.WATERMARK_EVIDENCE_RECEIVED, EventCategory.CANDIDATE_SESSION_STARTED):
                signals.append(
                    CorrelationSignal(
                        signal_id=f"SIG-{ev.event_id}",
                        strength_class=EvidenceStrengthClass.CIRCUMSTANTIAL,
                        reason=f"Authenticated {ev.category.value}; this does not establish leak origin.",
                        event_ids=(ev.event_id,),
                        centre_id=ev.centre_id,
                        paper_id=ev.paper_id,
                    )
                )
            elif ev.category in (
                EventCategory.CAMERA_CAPABLE_DEVICE_DETECTED,
                EventCategory.SCREEN_CAPTURE_ALERT,
                EventCategory.PRE_RELEASE_ACCESS_ATTEMPT,
                EventCategory.AUTHORIZATION_FAILURE,
                EventCategory.CROSS_CENTRE_ACCESS_ATTEMPT,
                EventCategory.UNUSUAL_EXPORT_ACTIVITY,
            ):
                overlap_note = ""
                if ev.centre_id and ev.centre_id in attributed_centres:
                    overlap_note = (
                        f" Centre {ev.centre_id} also appears in GhostTrace candidate exposure; "
                        "related signal only — does not prove individual photography or disclosure."
                    )
                elif ev.centre_id and attributed_centres and ev.centre_id not in attributed_centres:
                    overlap_note = (
                        f" Centre {ev.centre_id} does not match top GhostTrace attributed centres {sorted(attributed_centres)}."
                    )
                signals.append(
                    CorrelationSignal(
                        signal_id=f"SIG-{ev.event_id}",
                        strength_class=EvidenceStrengthClass.CIRCUMSTANTIAL,
                        reason=f"Authenticated {ev.category.value} at centre={ev.centre_id or 'unknown'}.{overlap_note}",
                        event_ids=(ev.event_id,),
                        centre_id=ev.centre_id,
                        paper_id=ev.paper_id,
                    )
                )
                if ev.centre_id:
                    hypotheses.append(
                        f"Circumstantial local alert at {ev.centre_id} ({ev.category.value}); requires human review."
                    )
            elif ev.category == EventCategory.AUDIT_INTEGRITY_FAILURE:
                conflicts.append(
                    f"Audit integrity failure reported by {ev.source_component} ({ev.event_id}); affected audit records untrusted."
                )
                signals.append(
                    CorrelationSignal(
                        signal_id=f"SIG-{ev.event_id}",
                        strength_class=EvidenceStrengthClass.CONFLICTING,
                        reason="Audit chain integrity failure detected.",
                        event_ids=(ev.event_id,),
                    )
                )

        if not has_release_event:
            missing.append("No verified RELEASE_CONFIRMED record; disclosure timing and actual decryption remain unconfirmed.")
        if audit_chain_status != "chain_verified":
            missing.append(f"Audit verification status: {audit_chain_status}.")

        return CorrelationResult(
            exam_id=exam_id,
            signals=tuple(signals),
            competing_hypotheses=tuple(dict.fromkeys(hypotheses)),
            conflicting_findings=tuple(conflicts),
            missing_evidence=tuple(missing),
            individual_guilt_established=False,
        )
