# M3 (GhostTrace / GhostBrain / GhostResponse) — ownership and status

**Owner:** Nishchal (Member 2), who took over from Pranav on 2026-12-10, authorised by Sujith (M1). Pranav's
milestones are preserved in history: 2b8616f, 825bd86, 5d50ebb, cd2a9b6, d107e5a, 1f98189, a9dd666, 4018f67,
3825eb2, 4fefeae, 8acabde. Branch: `m3/ghostbrain`. M1 infrastructure (`backend/forensics`, `backend/api`,
`backend/core`, `backend/schemas`) was **not** modified.

## Status legend
IMPLEMENTED+TESTED · IMPLEMENTED-UNVERIFIED · PARTIAL · ADVISORY-ONLY · BLOCKED · DEFERRED

| Area | Status | Evidence |
|---|---|---|
| Schema v1.2.0 migration (D046) | IMPLEMENTED+TESTED | `score_kind=heuristic_score` everywhere and no posterior/interval emitted; `attribution_score()` accessor; `test_attribution.py`, `test_uncertainty_contract.py` |
| GhostTrace matching/attribution/abstention | IMPLEMENTED+TESTED | R19–R24 tests; numeric/negation/operator near-variants excluded from attribution (D048) |
| Detailed evidence (`investigate_forensic_details`) through the M1 vault | IMPLEMENTED+TESTED | `test_forensic_integration.py` (adapter_mode verified), `tests/forensics/test_integration.py` |
| Exam-scoped bank cache (3825eb2) | IMPLEMENTED+TESTED | `test_security.py`, `test_phase1_adversarial.py` |
| Signed assignment verification states | IMPLEMENTED+TESTED | `test_assignment_verification_status_is_reported_without_inferring_guilt[None/invalid]` |
| GhostBrain production service | IMPLEMENTED+TESTED | `make_ghostbrain(context=...)`; constructor now fails closed on forged/synthetic dependencies (425fbc0) |
| GhostBrain HTTP (M1 3711c36) | IMPLEMENTED+TESTED | `tests/forensics/test_ghostbrain_api.py` (3 tests pass) |
| GhostResponse | ADVISORY-ONLY | Defaults: `FailClosedApprovalVerifier`, `FailClosedExecutionAdapter`. M1 `Ed25519ApprovalVerifier` is compatible (`test_response_actions_auth.py`). No production executor exists, and `make_ghostresponse(brain)` accepts only the synthetic orchestrator. Production recommendations come from `ProductionGhostBrainService` and are never executed |
| Recovery fairness | PARTIAL | `RecoveryPlanner` uses the shared `FairnessVerifier` protocol. GhostForge's `make_fairness_verifier()` lives on `m2/paper-engine` and is not merged here, so the status is "unavailable" unless one is injected |
| PDF intake on Windows | IMPLEMENTED+TESTED (fail-closed) | D043: Windows rejects with `sandbox_unavailable`. M3 tests are platform-aware. 11 M1 `tests/forensics` PDF tests assume POSIX limits and fail on Windows |
| Windows acceptance of POSIX-only checks | BLOCKED (platform) | 2 M1 permission tests (`st_mode & 0o77`) fail on Windows, see below |
| GhostShield (screen-capture protection, camera detection, watermarking) | DEFERRED | Not implemented. No claim of screenshot or camera protection |
| GhostWatch (authorised public-source monitoring) | DEFERRED | Not implemented |

## Public interfaces (actual code)
- `backend.leak_intelligence.make_investigator() -> GhostTraceInvestigator`
  - `.investigate(leak, bank, papers, assignments) -> LeakReport`
  - `.investigate_with_evidence(leak, inputs: ForensicInputs) -> LeakReport`
  - `.investigate_forensic_details(leak, inputs: ForensicInputs) -> (LeakReport, ForensicEvidenceBundle)`
  - `.investigate_detailed(leak, bank, papers, assignments) -> (LeakReport, ForensicEvidenceBundle)`
- `backend.leak_intelligence.attribution.attribution_score(a) -> float`: heuristic value, or calibrated probability only when `score_kind=calibrated_posterior`.
- `backend.leak_intelligence.brain.orchestrator.make_ghostbrain(*, context=None, db_path=None, data_provider=None, evidence_dir=None, synthetic_mode=False, evidence_store=None, audit_adapter=None)`
  - With `context` (a real M1 `ForensicContext`), it returns `ProductionGhostBrainService`. Synthetic mode, local storage, and foreign or synthetic adapters raise.
  - Without `context`, it requires `synthetic_mode=True` (tests only).
  - `GhostBrainOrchestrator.__init__` rejects `synthetic_mode=False`.
- `ProductionGhostBrainService(context: ForensicContext, *, data_provider: ForensicContextExamDataProvider|None, evidence_store: M1EvidencePortAdapter|None, audit_adapter: ForensicContextAuditAdapter|None)`: exact types are enforced.
  - `.analyze_leak(submission, *, source_evidence_id, caller: CallerContext, actor: Actor, grant_id=None) -> ProductionAnalysisResult`
- `backend.leak_intelligence.response.make_ghostresponse(brain, *, approval_verifier=None, execution_adapter=None, fairness_verifier=None, assignment_state_verifier=None, executor_config=None)`
- `ApprovalVerifier.verify(ApprovalToken) -> (bool, str)`
- `ActionExecutionAdapter.execute/reconcile(ResponseActionRecord) -> ExecutionResult`
- Missing for operational execution: a production `ActionExecutionAdapter` with signed execution receipts, an M1 authority executor, multi-party approval for HIGH_IMPACT actions, and a combined-fairness check over all redistributed centres.

## Benchmarks (synthetic only; not real-world accuracy, calibration or legal proof)
| Evaluation | Cases | Match P / R / F1 | Top-1 / Top-3 | Mixed P / R | Setter | Fabricated rejection | False-pos. attribution | Abstention | Latency |
|---|---|---|---|---|---|---|---|---|---|
| M3 simulator world (3,000 q / 1,500 p), seeds 2026, 7331, 90210 | 14 each | 1.0 / 1.0 / 1.0 | 1.0 / 1.0 | 1.0 / 1.0 | 1.0 | 1.0 | 0.0 | 0.0 | ~380–410 ms |
| **GhostForge world** (independent templated bank), held-out seeds 5000–5019 | 280 | 0.9986 / 0.9947 / 0.9967 | 1.0 / 1.0 | 1.0 / 1.0 | 1.0 | 1.0 | 0.0 | 0.0 | ~196–298 ms |
| Near-variant probe: 40 fabricated items, one number changed per stem | 1 leak | 39 matched as EDITED (33 to their origin) | — | — | — | before D048: attributed to 3 papers. **After: inconclusive, 0 papers** | — | — | 0.4 s |

The perfect scores reflect the simulator's limits:
- Topic-disjoint vocabulary and `alt_`-prefixed word edits.
- Each case leaks from the first selected papers.
- ECE/Brier of 0 come from top heuristic scores of 1.0 on easy cases.

The GhostForge world is harder (near-identical template families), and the near-variant probe found a real defect, now fixed (D048). Real-world calibration is not measured, so `calibrated_posterior` is never emitted. Reproduce with `world_from_ghostforge_export("data/ghostforge/<exam>")` plus `run_benchmark(world=..., eval_seed=s)`. That needs a GhostForge export, from `python -m backend.paper_engine.cli generate` on `m2/paper-engine`.

## Tests on this branch (Windows 11, Python 3.13, 2026-12-10)
- `tests/leak_intelligence`: **92 passed, 2 skipped**. The skips are the POSIX-only PDF extraction tests; the Windows fail-closed test replaces them.
- `tests/leak_intelligence + tests/forensics + test_uncertainty_contract + test_schemas`: 213 passed, 3 skipped, 11 failed. All 11 are M1 PDF tests expecting POSIX sandbox limits.
- `tests/test_requirements_traceability.py`: 28 passed, 1 skipped.
- Full-repository regression run: **not run in this session**.

## Windows reproduction (for M1)
```
.venv\Scripts\python -m pytest tests/leak_intelligence -q
.venv\Scripts\python -m pytest tests/forensics/test_pdf_intake.py tests/forensics/test_forensic_api.py -q   # 11 fail: POSIX sandbox expected (D043)
.venv\Scripts\python -m pytest tests/forensics/test_vault.py::test_no_plaintext_or_key_in_db_or_blob tests/release/test_local_server.py::test_operator_functions_require_operator_token -q   # POSIX st_mode checks
```
Windows acceptance of the M1 file-ACL and PDF-sandbox controls needs M1 to decide on platform-aware assertions. M3 does not bypass them.

## Remaining actions
1. M1: decide on the Windows handling for the 11 PDF tests and the 2 permission tests (D043).
2. Merge `m2/paper-engine` (Sujith's consolidation) so recovery planning can inject `make_fairness_verifier()`.
3. M4 (`m4/aegis-frontend`, not merged here): render by `score_kind`. Show heuristic scores as "ranking score (uncalibrated)", never as a % or probability, and label recommendations "advisory — not executed".
4. Run the full-repository regression on the consolidated branch.
