# backend/leak_intelligence — Owner: Member 3 (GhostTrace)

**Status: Phases 1-3 implemented; Phase 5 integration remains partial.** Only Member 3 edits this directory.

## Modules
- `ingestion.py`: `EvidenceIngestor`, `IngestConfig`, and `M1IsolatedPdfParserAdapter` (delegates untrusted PDF parsing to M1's `backend.forensics.pdf_intake` subprocess; rejects incomplete extraction; preserves parser flags and original-byte SHA-256).
- `normalization.py`: `extract_questions_from_text`, `normalize_text`, `build_normalized_item`, `detect_meaningful_changes` (preserves math operators, numbers, negations).
- `matching.py`: `QuestionBankIndex`, `MatchConfig` (exact SHA-256 index + inverted token retrieval + RapidFuzz reranking + one-to-one matching + semantic-flip detection).
- `fingerprints.py`: `assess_paper_fingerprints` (distinguishes claimed vs observed question-id fingerprints; hash matches are not signature verification).
- `attribution.py`: `SourceAttributionEngine` (candidate/selected inverse-frequency weighting, LCS order concordance, bounded mixed-source search up to 3 papers with complexity penalty, setter-memory concentration).
- `uncertainty.py`: `StatisticalModelConfig`, `softmax_log_scores`, `posterior_credible_interval`, `compute_ece_and_brier` (dependence-dampened posteriors, unknown/fabricated hypotheses).
- `exposure.py`: `analyze_exposure` (potential paper & centre exposure without mutating assignments).
- `reporting.py`: `build_leak_report`, `ForensicEvidenceBundle`, `redact_for_centre`.
- `investigator.py`: `GhostTraceInvestigator` implementing `ForensicInvestigator` (`backend/core/interfaces.py`).
- `simulator.py`: Deterministic synthetic exam world & 16-scenario labeled leak simulator.
- `benchmark.py`: Held-out synthetic benchmark runner (`python -m backend.leak_intelligence.benchmark`); scores apply only to generated cases, and ECE/Brier are not calibration evidence.

## Factory
- Phase 1: `from backend.leak_intelligence import make_investigator` returns `GhostTraceInvestigator` conforming to `ForensicInvestigator`. `investigate_with_evidence(leak, inputs)` consumes M1 `ForensicInputs`, checking exam scope, question-id membership, M1 paper hashes, and setter portfolios; `investigate_forensic_details(...)` retains the central-only evidence bundle.
- Phase 2: `from backend.leak_intelligence.brain import make_ghostbrain` returns the standalone `GhostBrainOrchestrator` only when called without a production context. Passing `context=` fails closed with `ProductionGhostBrainIntegrationPending`; do not substitute its synthetic provider or local storage in production.
- Phase 3: `from backend.leak_intelligence.response import make_ghostresponse` returns `GhostResponseService` (`plan_for_incident`, `execute_action`, `plan_recovery`, `get_action`, `list_actions`).

## GhostResponse Modules (`backend/leak_intelligence/response/`)
- `actions.py`: `ResponseActionRecord`, `ResponseActionState` (11 states + validated transitions), `ActionTier`, `ResponseStore`.
- `authorization.py`: `ApprovalToken`, `ApprovalVerifier` (`FailClosedApprovalVerifier` default; `SimulatedApprovalVerifier` for tests), `AuthorizationGateway` (bound to required approver role, incident/exam/action/targets/assessment_version/policy/commitment/expiry + replay & separation-of-duties checks).
- `playbooks.py`: `ACTION_TIER_MAP`, `build_playbook_actions` (6 deterministic playbooks).
- `execution.py`: `ActionExecutionAdapter` (`FailClosedExecutionAdapter` default; `SimulatedExecutionAdapter` for tests), `ActionExecutor` (concurrency lock, flood limits, and reconciliation before retry after any uncertain adapter outcome).
- `recovery.py`: `RecoveryPlanner` (read-only alternative paper ranking, complete proposed-set `FairnessVerifier` revalidation, frozen assignment gate, and online/offline redistribution checks). Cryptographic assignment proof verification remains an M1 provider responsibility.
- `service.py`: `GhostResponseService`, `make_ghostresponse()`.

## GhostBrain Modules (`backend/leak_intelligence/brain/`)
- `events.py`: `SecurityEvent`, `EventCategory` (13 categories), `ProvenanceStatus`, `CallerContext`, `from_audit_event()` adapter.
- `gateway.py`: `EventGateway` (provenance enforcement, replay/conflict detection, backpressure & flood limits).
- `evidence.py`: `ChainOfCustodyRecord`, `LocalSyntheticEvidenceStore`, `FailClosedProductionEvidenceStore`.
- `storage.py`: `GhostBrainStorage` (separate parameterized SQLite DB with pending job queue).
- `incidents.py`: `IncidentManager`, `IncidentState` (11 states + validated transitions).
- `correlation.py`: `CorrelationEngine` (exam-scoped, deduplicated signal correlation).
- `audit.py`: `ReadOnlyAuditAdapter` (inspects `AuditLog` without reimplementing crypto).
- `risk.py`: `RiskAssessor`, `RiskAssessment`, `SeverityLevel` (multi-dimensional deterministic policy).
- `policy.py`: `DecisionEngine`, `ActionRecommendation` (13 action types; recommendation status separate from execution status).
- `orchestrator.py`: `GhostBrainOrchestrator`, `ExamDataProvider`, `SyntheticExamDataProvider`, `make_ghostbrain()`.

## Integration & Dependency Notes for Member 1
- PDF parsing uses M1's isolated parser. It preserves extraction flags and rejects truncated text; OCR is not provided. On Windows the worker still runs as an isolated subprocess with a parent timeout and audit-hook restrictions, but Python's `resource` module is unavailable, so POSIX rlimits are not applied. The parser does not execute PDF actions, JavaScript, attachments or links.
- Production evidence storage: `FailClosedProductionEvidenceStore` fails closed until Member 1's encrypted storage adapter is wired.
- Production GhostBrain remains pending: M1's `load_ghostbrain(context)` factory hook must be wired to the M1 `IncidentStore`, `EvidencePort`, authenticated actor, verified release/audit snapshots, and non-synthetic exam inputs. GhostBrain HTTP routes are still unimplemented; M1 owns that API work.
- Release records: `CentreAssignment` does not track whether a selected paper was actually decrypted/released; GhostTrace and GhostBrain report this as an explicit limitation.
- API wiring: Expose `make_ghostbrain()` endpoints in `backend/api` (auth-gated central-only for assessments/recommendations; redacted for centres) and wire `ExamDataProvider` + `ReadOnlyAuditAdapter` to M1/M2 services.
- Requirements matrix (`tests/requirements_matrix.py` / `docs/TESTING.md`): Member 3 verified tests for R19–R24 pass under `tests/leak_intelligence/` (`test_matching.py`, `test_decoys.py`, `test_attribution.py`) for Member 1 to update status.
