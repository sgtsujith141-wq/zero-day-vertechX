"""GhostTrace ForensicInvestigator implementation (Member 3)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

from backend.integrity.synthetic import paper_sha256
from backend.schemas.models import (
    CentreAssignment,
    LeakReport,
    LeakSubmission,
    Paper,
    Question,
)

from .attribution import SourceAttributionEngine
from .exposure import analyze_exposure
from .fingerprints import assess_paper_fingerprints
from .ingestion import EvidenceIngestionError, EvidenceIngestor, IngestConfig
from .matching import MatchConfig, QuestionBankIndex
from .reporting import ForensicEvidenceBundle, build_leak_report
from .uncertainty import StatisticalModelConfig

if TYPE_CHECKING:
    from backend.forensics.integration import ForensicInputs


class GhostTraceInvestigator:
    """Implements backend.core.interfaces.ForensicInvestigator."""

    def __init__(
        self,
        *,
        ingest_config: IngestConfig | None = None,
        match_config: MatchConfig | None = None,
        stats_config: StatisticalModelConfig | None = None,
    ) -> None:
        self.ingest_config = ingest_config or IngestConfig()
        self.match_config = match_config or MatchConfig()
        self.stats_config = stats_config or StatisticalModelConfig()
        self._ingestor = EvidenceIngestor(config=self.ingest_config)
        self._attribution = SourceAttributionEngine(config=self.stats_config)
        self._cached_bank_key: tuple[str, ...] | None = None
        self._cached_index: QuestionBankIndex | None = None

    def investigate(
        self,
        leak: LeakSubmission,
        bank: Sequence[Question],
        papers: Sequence[Paper],
        assignments: Sequence[CentreAssignment],
    ) -> LeakReport:
        report, _ = self.investigate_detailed(leak, bank, papers, assignments)
        return report

    def investigate_with_evidence(
        self,
        leak: LeakSubmission,
        inputs: ForensicInputs,
    ) -> LeakReport:
        report, _ = self.investigate_forensic_details(leak, inputs)
        return report

    def investigate_forensic_details(
        self,
        leak: LeakSubmission,
        inputs: ForensicInputs,
    ) -> tuple[LeakReport, ForensicEvidenceBundle]:
        if leak.exam_id != inputs.exam_id:
            raise EvidenceIngestionError("Leak exam_id does not match the authorized forensic input scope.")
        if inputs.audit.exam_id != inputs.exam_id or inputs.release_evidence.exam_id != inputs.exam_id:
            raise EvidenceIngestionError("Audit or release evidence contains an out-of-scope exam_id.")
        if any(p.exam_id != inputs.exam_id for p in inputs.papers):
            raise EvidenceIngestionError("Paper data contains an out-of-scope exam_id.")
        if any(a.exam_id != inputs.exam_id for a in inputs.assignments):
            raise EvidenceIngestionError("Assignment data contains an out-of-scope exam_id.")
        paper_ids = {paper.paper_id for paper in inputs.papers}
        if set(inputs.paper_membership) != paper_ids or set(inputs.paper_fingerprints) != paper_ids:
            raise EvidenceIngestionError("Forensic paper membership or fingerprint scope does not match the papers.")
        for paper in inputs.papers:
            membership = inputs.paper_membership.get(paper.paper_id)
            if membership is None or tuple(paper.question_ids) != tuple(membership):
                raise EvidenceIngestionError(
                    f"Forensic paper membership mismatch for paper {paper.paper_id}."
                )
            fingerprint = inputs.paper_fingerprints.get(paper.paper_id)
            if (
                fingerprint != paper.paper_sha256
                or fingerprint != paper_sha256(paper.question_ids)
            ):
                raise EvidenceIngestionError(
                    f"Forensic paper fingerprint mismatch for paper {paper.paper_id}."
                )

        setter_portfolios: dict[str, set[str]] = {}
        for question in inputs.bank:
            setter_portfolios.setdefault(question.protected.setter_id, set()).add(
                question.content.question_id
            )
        if {
            setter: set(question_ids)
            for setter, question_ids in inputs.setter_portfolios.items()
        } != setter_portfolios:
            raise EvidenceIngestionError(
                "Forensic setter portfolios do not match the authorized question bank."
            )

        report, bundle = self.investigate_detailed(
            leak,
            inputs.bank,
            inputs.papers,
            inputs.assignments,
        )
        contextual_report = report.model_copy(
            update={
                "limitations": list(dict.fromkeys(
                    [*report.limitations, *self._forensic_context_limitations(inputs)]
                ))
            }
        )
        return contextual_report, bundle

    def investigate_detailed(
        self,
        leak: LeakSubmission,
        bank: Sequence[Question],
        papers: Sequence[Paper],
        assignments: Sequence[CentreAssignment],
    ) -> tuple[LeakReport, ForensicEvidenceBundle]:
        self._validate_inputs(bank, papers, assignments)
        record = self._ingestor.ingest_submission(leak)

        index = self._get_or_build_index(bank)
        detailed_matches = index.match_items(record.items, config=self.match_config)

        matched_qids = {
            m.question_id for m in detailed_matches if m.question_id is not None
        }
        fingerprints = assess_paper_fingerprints(
            record.items,
            leak.source_description,
            papers,
            matched_qids,
        )
        attribution = self._attribution.attribute(
            detailed_matches, bank, papers, assignments, fingerprints
        )
        exposure = analyze_exposure(detailed_matches, papers, assignments)
        return build_leak_report(
            leak=leak,
            evidence_sha256=record.evidence_sha256,
            detailed_matches=detailed_matches,
            attribution=attribution,
            exposure=exposure,
            fingerprints=fingerprints,
        )


    @staticmethod
    def _forensic_context_limitations(inputs: ForensicInputs) -> tuple[str, ...]:
        limitations = [
            "Paper attributions and listed centre_ids are hypotheses about content overlap and assigned exposure, not proof that a centre or person disclosed content.",
            "Heuristic ranking scores and posterior-shaped fields are not calibrated real-world probabilities; do not interpret them as guilt probabilities.",
            "A centre-signed decryption event is an authenticated attestation, not hardware-backed proof of disclosure.",
            "Actor-reported timestamps are untrusted; missing offline synchronization leaves release status uncertain.",
            "Signed assignment proof verification is not included in ForensicInputs; assignment-based exposure remains advisory.",
            "Audit signature, chain, checkpoint, anchor, and synchronization statuses must be interpreted separately; unavailable or pending states do not prove tampering.",
            (
                f"Release evidence snapshot {inputs.release_evidence.snapshot_sha256} "
                f"(taken {inputs.release_evidence.taken_at}; state {inputs.exam_state}; "
                f"access basis {inputs.access_basis}) reports counts {inputs.release_evidence.counts}."
            ),
            (
                f"Audit snapshot {inputs.audit.snapshot_sha256} statuses: "
                f"chains={sorted({chain.chain_status.value for chain in inputs.audit.chains})}, "
                f"checkpoints={sorted({chain.checkpoint_status.value for chain in inputs.audit.chains})}, "
                f"anchors={sorted({chain.anchor_status.value for chain in inputs.audit.chains})}, "
                f"sync={sorted({chain.sync_status.value for chain in inputs.audit.chains})}."
            ),
        ]
        counts = inputs.release_evidence.counts
        if counts.get("token_issued", 0):
            limitations.append(
                "A release token was issued for this exam; token issuance alone does not confirm decryption."
            )
        if counts.get("decryption_unconfirmed", 0):
            limitations.append(
                "Some centres have unconfirmed decryption status; missing offline synchronization is not evidence of misconduct."
            )
        return tuple(limitations)

    def _get_or_build_index(self, bank: Sequence[Question]) -> QuestionBankIndex:
        key = tuple(q.content.question_id for q in bank)
        if self._cached_index is not None and self._cached_bank_key == key:
            return self._cached_index
        idx = QuestionBankIndex(bank)
        self._cached_bank_key = key
        self._cached_index = idx
        return idx

    @staticmethod
    def _validate_inputs(
        bank: Sequence[Question],
        papers: Sequence[Paper],
        assignments: Sequence[CentreAssignment],
    ) -> None:
        if not bank:
            raise EvidenceIngestionError("Question bank cannot be empty.")
        bank_ids = {q.content.question_id for q in bank}
        if len(bank_ids) != len(bank):
            raise EvidenceIngestionError("Duplicate question_id detected in question bank.")
        paper_ids = {p.paper_id for p in papers}
        if len(paper_ids) != len(papers):
            raise EvidenceIngestionError("Duplicate paper_id detected in paper data.")
        assignment_ids = {a.assignment_id for a in assignments}
        if len(assignment_ids) != len(assignments):
            raise EvidenceIngestionError("Duplicate assignment_id detected in assignment data.")
        for p in papers:
            unknown_q = set(p.question_ids) - bank_ids
            if unknown_q:
                raise EvidenceIngestionError(
                    f"Paper {p.paper_id} references unknown question_ids (e.g. {sorted(unknown_q)[0]})."
                )
        for a in assignments:
            if papers and a.selected_paper_id not in paper_ids:
                raise EvidenceIngestionError(
                    f"Assignment {a.assignment_id} references unknown selected_paper_id {a.selected_paper_id}."
                )


def make_investigator() -> GhostTraceInvestigator:
    """Zero-argument factory required by the forensic integration contract."""
    return GhostTraceInvestigator()
