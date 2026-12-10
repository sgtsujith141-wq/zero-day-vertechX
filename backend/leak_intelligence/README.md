# backend/leak_intelligence — Owner: Member 3 (GhostTrace)

**Status: Phase 1 implemented.** Only Member 3 edits this directory.

## Modules
- `ingestion.py`: `EvidenceIngestor`, `IngestConfig`, `PdfParserAdapter` (fail-closed `UnconfiguredPdfParserAdapter` when no approved PDF library is installed; SHA-256 before normalization; path-traversal & size/page/count limits; deduplication).
- `normalization.py`: `extract_questions_from_text`, `normalize_text`, `build_normalized_item`, `detect_meaningful_changes` (preserves math operators, numbers, negations).
- `matching.py`: `QuestionBankIndex`, `MatchConfig` (exact SHA-256 index + inverted token retrieval + RapidFuzz reranking + one-to-one matching + semantic-flip detection).
- `fingerprints.py`: `assess_paper_fingerprints` (distinguishes claimed vs observed vs `canonical_sha256`-verified fingerprints).
- `attribution.py`: `SourceAttributionEngine` (candidate/selected inverse-frequency weighting, LCS order concordance, bounded mixed-source search up to 3 papers with complexity penalty, setter-memory concentration).
- `uncertainty.py`: `StatisticalModelConfig`, `softmax_log_scores`, `posterior_credible_interval`, `compute_ece_and_brier` (dependence-dampened posteriors, unknown/fabricated hypotheses).
- `exposure.py`: `analyze_exposure` (potential paper & centre exposure without mutating assignments).
- `reporting.py`: `build_leak_report`, `ForensicEvidenceBundle`, `redact_for_centre`.
- `investigator.py`: `GhostTraceInvestigator` implementing `ForensicInvestigator` (`backend/core/interfaces.py`).
- `simulator.py`: Deterministic synthetic exam world & 16-scenario labeled leak simulator.
- `benchmark.py`: Held-out synthetic benchmark runner (`python -m backend.leak_intelligence.benchmark`).

## Factory
`from backend.leak_intelligence import make_investigator` returns `GhostTraceInvestigator` conforming to `ForensicInvestigator`.

## Integration & Dependency Notes for Member 1
- PDF text extraction: `pypdf` (or another approved PDF parser) is not in `backend/requirements.txt`; `UnconfiguredPdfParserAdapter` fails closed until an approved dependency is added.
- Release records: `CentreAssignment` does not track whether a selected paper was actually decrypted/released; GhostTrace explicitly reports this limitation.
- Requirements matrix (`tests/requirements_matrix.py` / `docs/TESTING.md`): Member 3 verified tests for R19–R24 pass under `tests/leak_intelligence/` (`test_matching.py`, `test_decoys.py`, `test_attribution.py`) for Member 1 to update status.
