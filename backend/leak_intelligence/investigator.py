"""GhostTrace ForensicInvestigator implementation (Member 3)."""

from __future__ import annotations

from typing import Sequence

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
        report, _ = self.investigate_with_evidence(leak, bank, papers, assignments)
        return report

    def investigate_with_evidence(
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
