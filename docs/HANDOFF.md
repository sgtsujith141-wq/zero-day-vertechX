# Handoff log

Newest entry first. Every milestone appends an entry (see `AGENTS.md` §5).

---

## M1-FINAL — M3 takeover and backend consolidation · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)
**Branch:** `m1/final-integration`, created from `m3/ghostbrain` @ `8acabde`.
- That commit contains `3711c36` (GhostBrain HTTP), `28aac11` (schema v1.2.0), `3825eb2` (M3 hardening) and all M2 GhostForge content. Only M2's merge commit `cacf5ca` is not an ancestor, and it adds no files.
- `m3/ghostbrain` and `m1/phase5-m3-integration` are unchanged as recovery baselines.
- The uncommitted M1-F1 docs were preserved in `git stash` ("M1-F1 frontend inventory") and carried over.

**What changed**
- **Schema v1.2.0 migration complete (D046/D048):**
  - GhostTrace attributions, `LeakReport.score_kind`, the evidence bundle and the GhostBrain hypotheses are all `heuristic_score`, uncalibrated.
  - No posterior or interval is published anywhere.
  - Readers use `uncertainty.attribution_score()`.
- **GhostTrace defects found by a new independent acceptance harness and fixed (D048):** M3's own tests had passed on its simulator.
  - Fabricated and scattered leaks were attributed to papers. Fixed with a scale-aware unexplained-item cost.
  - Value-, negation- and operator-changed items counted as evidence. They are now excluded and published as `decoy`.
  - Number-tokenizer bugs (`alt_63`→`3`, `-4 and`→`-4 a`).
  - Competing explanations now cover every hypothesis family.
  - Setter-memory reports carry an "authorship is not proof" caveat.
  - Report-id truncation collisions.
- **GhostBrain at exam scale:** the persisted `audit_verification` grew with the number of events (127 KB at 500 centres) and exceeded M1's 64 KiB incident limit. It is now a bounded projection: counts per status, a sample of non-verified entries, separate states kept, and the snapshot hash.
- **R19–R24 set to implemented** with evidence in docs/GHOSTTRACE_ACCEPTANCE.md, covering development and held-out seeds. **Synthetic only.** R28 stays pending.
- **`scripts/simulate_release.py`** now runs steps 16–21 in the same run: leak, GhostTrace, production GhostBrain incident, advisory recommendations, idempotent human review, and compliance.
- **Docs:**
  - new: FRONTEND_INTEGRATION (v1.2.0 types, incident workflow, error codes, visibility rules, factory signatures) and GHOSTTRACE_ACCEPTANCE;
  - outdated "501/headless/pending" statements reconciled in INTEGRATION, FORENSIC_INTEGRATION §14, SCHEMA_V1_2_MIGRATION, TASKS, TESTING and API_CONTRACTS.

**Tests (macOS 26.7.3 x86_64, Python 3.12)**
- Full suite including slow tests: **453 passed, 1 skipped (R28 pending), 0 failed** (547.7 s).
- `backend.schemas.export --check`: up to date. `tests.render_matrix --check`: in sync. `git diff --check`: clean.
- Targeted (leak_intelligence + forensics + uncertainty contract): all pass. Before this work, 35 of 196 targeted tests failed on `8acabde`, all from the schema migration.
- Acceptance: `pytest tests/leak_intelligence/test_acceptance_r19_r24.py`: 6 passed (slow, about 107 s).

**GhostTrace benchmark (synthetic GhostForge world)**

| | Development (66 cases) | Held-out (88 cases) |
|---|---|---|
| Matching precision / recall / F1 | 0.9996 / 0.9982 / 0.9989 | 0.9993 / 0.9970 / 0.9981 |
| Top-1 single-source | 36/36 | 48/48 |
| Mixed exact source set | 12/12 | 16/16 |
| Setter attribution | 6/6 | 8/8 |
| Fabricated with no definitive source | 6/6 | 8/8 |
| Scattered no-source abstention | 5/6 | 8/8 |
| False definitive attributions | 1 | 0 |
| Latency median / p95 | 0.16 / 0.22 s | 0.15 / 0.22 s |

**Full-scale integrated run:** one process, fresh v1.2.0 GhostForge export (`cli generate --exam EX-SIM500 --seed 2026`, 97.9 s), local Hardhat, `--lead 180`, 207.4 s total.
- 500 centres registered.
- 3,000 Q / 1,500 papers. Rasch spread 0.399 at −1/0/+1; 500 groups with 0 intra-centre overlap.
- Selection: 450 by superintendent, 50 by fallback. 500 frozen.
- Signed Merkle root re-verified; anchored on Hardhat and verified on-chain.
- Packages distributed. Pre-T release blocked; full trustee+centre collusion before T blocked.
- Approvals from trustees 1/3/5 (duplicate ignored).
- Online 400/400 (token 15.6 ms mean, decrypt 5.3 ms). Offline 100/100 in a network-blocked subprocess with the time service stopped (99 B / 132 B tokens).
- Leak of 30 released items + 3 fabricated:
  - GhostTrace: `single_paper`, correct top paper and source centre, 0 decoys published as matches, bundle vaulted;
  - production GhostBrain: incident accepted, 3 hypotheses (`heuristic_score`), 5 recommendations, `executed: false`;
  - review created, then `created=false` on replay; analysis replay → same incident.
- Audit: 1,399 events verified; checkpoint anchored.
- Live compliance: **R01–R27 pass, R28 pending**.
- The first attempt of this run failed on the 64 KiB limit above. It was fixed, a test was added, and the run was repeated from scratch.

**Platform:** native macOS verified. **Windows ACL and Windows PDF limits are NOT verified** (no Windows machine). The code fails closed (`icacls` failure raises; no rlimits → `sandbox_unavailable` unless explicitly opted in), and simulated-Windows tests pass on macOS. Docker is still only the backend and unverified.

**Not done / blockers**
- R28: frontend integration (M4).
- Frontend gaps G1–G11 (docs/FRONTEND_INTEGRATION.md §4), notably G3 (trustee signer) and G4 (superintendent signing route).
- Windows verification.
- GhostResponse stays advisory with no HTTP route.
- Real-world GhostTrace accuracy and calibration are unmeasured.

**Exact next action:** joint M1/M4 frontend session against `m1/final-integration`: agree G3/G4/G7/G8/G9, then implement R28's acceptance test. Do not merge to `main` until the frontend and full product are reviewed.

## M1-F1 — Frontend integration inventory · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)
Branch `m1/phase5-m3-integration` (v1.1.0). Docs only; no backend, frontend or schema change.
- `docs/FRONTEND_INTEGRATION.md`: auth mechanisms, all 78 routes (central 62, local 11, time 5; the frontend never calls time), page→endpoint map, gaps G1–G11, CORS/proxy guidance, startup, demo workflow, page test requirements.
- Blocking for a browser-only demo: G3 (no trustee signer; keys are server-side), G4 (no local selection-signing route). Other gaps: G1/G2 (static role tokens, no sessions), G5 (synthetic rosters), G6 (no setter workflow), G7 (no exam list), G8 (no next-actions), G9 (no per-centre last-sync).
## M3-T1 — M3 takeover: schema v1.2.0 migration, hardening, R19–R24 · 2026-12-10 · Nishchal (Member 2, M3 owner; Claude Code, Opus 5.5)
**Branch:** `m3/ghostbrain` (from 8acabde; commits c95a520, 425fbc0, 54f71a9 + docs commit). No M1-owned code changed.
**What changed:**
- M3 migrated to schema v1.2.0 (`score_kind=heuristic_score`, no posterior/interval).
- The `ProductionGhostBrainService` constructor fails closed on forged or synthetic dependencies.
- Fabricated numeric near-variants no longer drive attribution (D048).
- Added a GhostForge-world benchmark loader.
- R19–R24 marked implemented.
**Tests (Windows):**
- `tests/leak_intelligence`: 92 passed, 2 skipped.
- With `tests/forensics`: 213 passed, 3 skipped, 11 failed (all M1 POSIX-PDF tests, D043).
- Traceability: 28 passed, 1 skipped.
- Full regression: not run.
**Blockers:**
- M1 decision on Windows PDF and permission tests.
- `m2/paper-engine` not merged here, so recovery fairness reports "unavailable".
**Next:** Sujith consolidates `m2/paper-engine` + `m3/ghostbrain` (+ M4), then runs the full regression. Details: `docs/M3_STATUS.md`.

---

## M1-G2 — GhostBrain HTTP integration · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)
Branch `m1/phase5-m3-integration` (v1.1.0 baseline; schema v1.2.0 was kept separate at that integration point pending M3 migration).
- `backend/forensics/ghostbrain_api.py` wires M3's real `ProductionGhostBrainService` to 10 routes: the 7 documented ones plus `assessments`, `hypotheses` and `security-events`. Security model in D047; contract in API_CONTRACTS "GhostBrain". `ForensicContext.verify_grant_incident` added.
- Tests: `tests/forensics/test_ghostbrain_api.py` (7, real service). Full suite **412 passed, 7 skipped, 2 failed**. Both failures are M3-owned `adapter_mode` assertions (unchanged). `export --check`: up to date.
- Not done: GhostResponse on HTTP (advisory only, by design); M4 agreement on the three new routes.

## M1-S12 — Shared schema v1.2.0 uncertainty contract · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)
Branch `m1/schema-v1.2.0` @ `28aac11` (from `e9b1f84`). This schema change was kept off `m1/phase5-m3-integration` until M3 migrates; it is now being integrated into `m3/ghostbrain`.
- `ScoreKind`, `HeuristicScore`, `CalibratedPosterior`; `PaperAttribution`/`SetterAttribution`/`LeakReport.score_kind`; strict validation; schemas and fixtures regenerated (`export --check` up to date). D046, docs/SCHEMA_V1_2_MIGRATION.md.
- Results on this branch: non-slow suite excluding `tests/leak_intelligence`: **329 passed, 7 skipped, 1 failed** (real GhostTrace over HTTP); `tests/leak_intelligence`: **29 failed, 51 passed**, due to M3's v1.1.0 field construction. `/leaks` with real GhostTrace fails until M3 migrates.
- GhostResponse unchanged and advisory.

## M1-P5c — M2 takeover: GhostForge wired end to end · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)
Working tree on `m1/phase5-m3-integration` (UNCOMMITTED, awaiting Sujith's authorization). M2's remote `cacf5ca` contains no GhostForge changes beyond `d462751` (it only merges M1 `d622dd9`). Nishu's reported "five follow-up files" are NOT on the remote.
- `POST /papers:generate` (real M2 factories → same gate, no fixture fallback, 501 if absent) and `GET /analytics/papers` (aggregates for M4). D045.
- `tests/paper_engine/test_backend_integration.py`: 4 tests on the full-scale GhostForge run over the authenticated API (in-process).
- Real TCP localhost: `scripts/http_ingest_ghostforge.py --generate` → 1,500 papers in 89.7 s, groups kept (overlap 0), R03–R09 pass live (`docs/evidence_ghostforge_http_generate.json`). File-ingest path: `docs/evidence_ghostforge_http_ingest.json`. Release workflow on GhostForge papers: `docs/evidence_ghostforge_simulation_report.json`.
- **M2 checklist (20):** 1–20 VERIFIED, except **2 is PARTIAL**: difficulties are synthetic estimates, not calibrated from real responses. 6 = 500 selected via M1's real blind selection; 12 = actual within-centre overlap 0/0; 19 = authenticated HTTP ingestion, both in-process and over TCP.

## M3-P6 — GhostTrace and GhostResponse security review · 2026-12-10 · Member 3 (Pranav)

**Branch / commit:** `m3/ghostbrain` @ `3825eb2` (based on merge baseline `4018f67`).

**What changed**
- Bound the GhostTrace question-index cache to exam ID, complete question-bank contents and an index version; synchronized cache access. Forensic limitations now distinguish signed assignment verification as valid, invalid, or unavailable/incomplete, and are included in both the report and encrypted evidence bundle.
- Hardened GhostResponse execution against concurrent executors sharing a store, external callers probing/reconciling action state, interrupted `EXECUTING` actions, and unknown adapter outcomes. A persisted in-flight action is reconciled before any retry; simulated execution remains explicitly simulated.
- Recovery now requires a trusted verifier for the complete frozen assignment state and complete exam-scoped assignments, plus a global fairness report that covers the exact proposed exam/paper set and passes all constraints. Recovery remains advisory, checks redistribution feasibility, and never mutates frozen assignments.
- Added focused regressions for cache isolation/mutation/concurrency, evidence-vault scope and confidentiality, signed assignment statuses, M1 Ed25519 approval-verifier compatibility, approval binding/replay, fail-closed constructors/executors, concurrent/restarted/uncertain execution, recovery verification, and the 10% edit boundary.
- Updated the Member 3 integration documentation. No shared schemas, M1 application code, dependencies, or non-M3 tests were changed in this commit.

**Tests / verification**
- Focused M3 security/integration tests: **23 passed**.
- Member 3 suite excluding the two Windows PDF-sandbox cases: **88 passed, 2 deselected**. The deselected M1-isolated PDF adapter cases cannot run because the M1 worker reports `sandbox_unavailable` on this Windows environment.
- Shared schema check: `.venv\Scripts\python.exe -m backend.schemas.export --check` → schemas and fixtures up to date.
- Synthetic benchmark: 14 generated scenarios, 3,000 questions, 1,500 papers; match F1/top-1, mixed-set precision/recall, setter accuracy and fabricated rejection measured 1.0; false-positive attribution 0.0; mean latency 222.34 ms. Synthetic-set diagnostics only; ECE/Brier are not real-world calibration evidence.
- Latest completed full regression (before the final unknown-adapter-status regression was added): **377 passed, 16 skipped, 18 failed, 9 errors, 1 warning**. Failures/errors include Windows PDF sandbox/ACL limitations and M1 integration tests expecting a different factory/API state. The final adapter-status regression passed in the focused 23-test run; the full suite was not rerun after it.
- Staged/committed scope was limited to M3 source/tests and the directly related integration guide; `git diff --cached --check` passed. No secrets, runtime databases, evidence, or cache artifacts were included.

**Outstanding integration dependencies / blockers**
- M1's incoming GhostBrain HTTP integration now provides the production routes; M4 agreement on the three additional routes remains open. M1 must continue to bind submitted leak content to the exact original evidence body and derive actors from authenticated requests.
- GhostResponse remains advisory and is not exposed over production HTTP. No production execution adapter or trusted production `AssignmentStateVerifier` is wired; absent adapters fail closed and recovery issues no replacement recommendation.
- Shared schema v1.2.0 is approved by M3 and is being integrated; M3/M4 migration remains pending, so existing GhostTrace v1.1.0 field construction and `/leaks` integration remain blocked until migrated. R19–R24 remain pending in the requirements matrix.
- Windows PDF sandbox behavior and secret-file ACL enforcement were not validated successfully by the full suite in this environment.

**Exact next action:** M3 to migrate GhostTrace and its tests to the approved v1.2.0 uncertainty contract, coordinating integration with M1/M4; M1/M4 to agree the three additional GhostBrain routes and request-to-evidence binding; M1 to provide an approved production execution path and trusted assignment-state verifier before any production GhostResponse recovery can be enabled. Do not begin Phase 4.

## M3-P5 continuation — Production GhostBrain providers · 2026-12-10 · Member 3 (Pranav)

**Branch / commit:** `m3/ghostbrain` @ `1f98189` (production integration; pushed to `origin/m3/ghostbrain`).
This entry records the earlier pre-M1-integration and pre-v1.2.0 status; the later M1-G2, M1-S12 and M3-P6 entries above supersede its route, assignment-verification and uncertainty-schema dependencies.

**What changed**
- Added `ProductionGhostBrainService`, bound to M1's `ForensicContext`, investigator-authorized inputs, restricted `EvidencePort`, verified audit/release snapshots, and append-only `IncidentStore`. Production factory calls reject synthetic providers and local GhostBrain storage.
- Added exam-scoped analysis, event/incident history, human review, persistence/replay protection, derived evidence storage, and explicit separation of human recommendations from execution.
- Release token issuance and unconfirmed decrypt events no longer establish disclosure timing. Only M1-verified decryption establishes post-release timing; simulated release claims are not labeled M1-verified.
- Tightened risk corroboration, documented heuristic attribution as uncalibrated, and made GhostResponse reject the production GhostBrain until M1 authorization, execution, and assignment verification providers are available.
- Added M1-backed tests for verified versus unconfirmed release, investigator authorization, exam isolation, evidence/persistence behavior, and service restart. Added focused regressions for R19–R24 edge cases and synthetic provenance.
- Updated the Member 3 README and integration guide with the production contract, limitations, and a synthetic-only frontend example. No M1-owned source, shared schemas, API, or dependencies were changed.

**Files modified / added**
- `backend/leak_intelligence/brain/production.py`, `brain/orchestrator.py`, `brain/events.py`, `brain/correlation.py`, `brain/risk.py`, package exports, `investigator.py`, `response/service.py`, and `README.md`.
- Focused tests under `tests/leak_intelligence/`, including `test_brain_production_integration.py`.
- `docs/INTEGRATION.md`, `docs/HANDOFF.md`.

**Tests / verification**
- The following results were collected on M3 HEAD before incoming M1 merge commit `ce8997a`; the merged tree has not been retested here.
- Focused production/provenance tests: `8 passed`.
- Full regression: `.venv\Scripts\python.exe -m pytest -q` → **329 passed, 21 skipped, 5 failed, 1 warning**. All five failures are outside M3 ownership: three M1 tests still expect the pre-merge absent factory/501 behavior; two M1 filesystem-mode tests inspect POSIX permission bits on Windows. The M3 tests passed.
- Shared schema check: `.venv\Scripts\python.exe -m backend.schemas.export --check` → schemas and fixtures up to date.
- Synthetic benchmark: 14 cases, 3,000 questions, 1,500 papers; match F1/top-1/mixed-set precision and recall/setter accuracy/fabricated rejection all measured 1.0; false-positive attribution 0.0; mean latency 288.98 ms. Generated-case results only; ECE/Brier are not calibration evidence.
- `git diff --check` passed. The changed-file list contained only scoped source, tests, and documentation; no credential, runtime database, evidence, or cache artifact appeared among the changed or untracked files.

**Outstanding integration dependencies / blockers**
- M1 still owns authenticated GhostBrain HTTP routes; the headless service is not endpoint wiring. The route must derive the investigator actor from M1 authentication and bind the parsed submission to the exact evidence body it stores. GhostBrain cannot read originals through `EvidencePort`.
- M1 signed-assignment verification is still absent, so exposure is advisory. Offline release remains uncertain until signed events synchronize.
- The approved v1.2.0 `score_kind` contract supersedes the earlier uncertainty-schema proposal; M3/M4 migration is still pending. R19–R24 remain pending in the requirements matrix until its owner updates it.
- GhostResponse remains unavailable for production until M1 supplies authorization, execution, and verified assignment providers.
- The full-suite failures above need M1-owned test updates and Windows-compatible permission assertions; they were not changed here.

**Exact next action:** M1 to wire and secure the GhostBrain routes, enforce request-to-evidence binding, and update stale integration tests; M1/M3 then run the production route acceptance test and agree the uncertainty field proposal. Keep signed-assignment verification and evidence-body binding as release blockers; do not begin Phase 4.

---

## M1-P5b — M3 d107e5a integration addendum · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)
Branch `m1/phase5-m3-integration` @ `ce8997a` (merges `m3/ghostbrain` @ `d107e5a`; M3 code and tests unmodified).
This records M1's integration state at the d107e5a merge point; the later M3 production implementation is documented in the continuation entry above.
- **GhostTrace adapter:** prefers `investigate_forensic_details(leak, inputs)` (signature-checked) and keeps the shared `investigate` protocol. It validates that every report and bundle identifier is in the authorised exam before storing anything. The bundle is vault-encrypted, investigator-only, and has no plaintext at rest (tests).
- **GhostBrain:** M3's factory now refuses a production context. `load_ghostbrain` → `IntegrationPending`, and the routes stay 501.
- **Item 8 (D044):** Ed25519 approval verifier, authenticated CallerContext and signed assignment verification in ForensicInputs, all tested against M3's real gateway. Execution adapter not built (fail-closed stays). Uncertainty schema not applied (awaiting M3 sign-off).
- **D043:** PDF worker fails closed where OS limits are unavailable (Windows), with an explicit recorded opt-in.
- **Results (macOS):** full suite **391 passed, 7 skipped, 2 failed**. Both failures are M3-owned tests in `tests/leak_intelligence/test_forensic_integration.py` asserting the old `adapter_mode` value, which conflicts with addendum item 1; M3 needs to update them (FORENSIC_INTEGRATION §11). `backend.schemas.export --check`: up to date. The Windows ACL, factory, vault and operator-token regressions pass (33).
- **Next:** M3 updates the two assertions and requests R19–R24; M1+M3 agree the uncertainty v1.2.0 contract and GhostBrain production dependencies; M1 wires GhostResponse to HTTP only once those exist.

---

## M1-P5 — Phase 5 integration and regression fixes · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)
Branch `m1/phase5-integration` (from `m1/allocation-groups` d622dd9, merges M2 `m2/paper-engine` d462751 with no conflicts; M2 code is unmodified).
- **Factory tests (D039):** the unavailable path is forced by substitution and returns 501, a protocol-violating factory is rejected, and the real GhostTrace test runs over HTTP only once merged (until then it is SKIPPED, not passed).
- **Windows secret files (D038):** `backend/security/secure_files.py` applies POSIX 0600/0700 or a Windows `icacls` owner-only ACL, failing closed. It covers every secret file: keystore, centre credentials, api_tokens, operator_token, the vault key and directory, and the time-service epoch DB. Tests skip as UNSUPPORTED when ACLs can't be verified. The Windows branch was verified only by a parser test on macOS; ACL enforcement on a real Windows host has not been verified yet. M2 and M3 need to run it on Windows.
- **D037 verified:** `tests/integration/test_simulation_timing.py`. A 1 s lead is reported as "not tested" (never as a pass); a 30 s lead runs the pre-T probe and blocks.
- **M2 integration (D040):**
  - M2 tests: 21/21 passed on the merged branch.
  - Real export (`cli generate --exam EX-SIM500 --seed 2026`): 3,000 questions, 40 setters × 75, 10 topics, 1,500 distinct papers, 500 groups with within-group overlap 0, spreads 0.3989/0.3988/0.3987, independent validation passed, M1 gate PASSED. Generation took 96.6 s here.
  - Live HTTP ingest (`scripts/http_ingest_ghostforge.py`, separate uvicorn process): 4.96 MB payload → 200 in 0.56 s; allocation `precomputed_groups`, intra-centre max overlap 0 (`docs/evidence_ghostforge_http_ingest.json`).
  - 500-centre simulation on GhostForge data (`--ghostforge-dir`, lead 150 s): online 400/400, offline 100/100, provisioning 26.0 s, pre-T probe 123.3 s before T, all adversarial checks blocked, 1,371 audit events verified. No chain RPC was used in this run, so nothing is anchored (`docs/evidence_ghostforge_simulation_report.json`).
  - R03–R09 are now implemented, with evidence. Live compliance (D041) passes R01–R09 on the real exam and FAILS them on synthetic fixtures.
- **M3 (late):** `m3/ghostbrain` @ feb2664 reached the remote after `6533fe3` was pushed. Trial-merged on `m1/phase5-m3-integration` with the M1-side fixes (D042):
  - real GhostTrace runs over HTTP with its bundle vaulted;
  - the GhostBrain loader is fail-closed and non-synthetic;
  - GhostResponse keeps M3's fail-closed defaults.
  M1 approval verifier and execution adapters are not built yet. R19–R24 stay pending (M3 to request; R24 blocked on the uncertainty contract). See FORENSIC_INTEGRATION §10. R28 is pending (M4).
- **Not done:** a `papers:generate` HTTP endpoint wired to M2 factories (the CLI export path is used instead); Docker is not verified.

---

## M3-P5 — GhostTrace forensic and PDF integration · 2026-12-10 · Member 3 (Pranav)
This entry records M3's earlier state at `feb2664`; the subsequent production integration is documented in the continuation entry above.

**Branch / base commit:** `m3/ghostbrain` @ `feb2664` (uncommitted Phase 5 work; no commit or push).

**What changed**
- Repaired the M1 `GhostTraceAdapter` contract with `investigate_with_evidence(leak, ForensicInputs)` while preserving the shared `investigate(leak, bank, papers, assignments)` contract and the internal `investigate_detailed(...)` path.
- Validated exam scope, paper membership, M1 paper hashes, setter portfolios, audit/release exam scope, and unique paper/assignment identifiers. Reports now carry the exact release/audit snapshot references and statuses plus limitations on unverified assignments, missing synchronization, and attribution.
- Added M1's isolated PDF parser as the default M3 parser. It preserves parser flags, rejects truncated text, and maps OCR-required scans explicitly. Windows subprocess isolation does not apply POSIX `resource` rlimits.
- Recognized both M1 comma-joined question-id hashes and legacy M3 canonical hashes without claiming signature verification.
- Removed question IDs from synthetic question stems, varied stem phrasing, and changed decoys to plausible same-subject items. Benchmark output explicitly marks its generated-case scope and non-calibrated ECE/Brier interpretation.
- `make_ghostbrain(context=...)` now fails closed instead of silently constructing a synthetic provider and separate local database. A production GhostBrain adapter and M1 HTTP routes remain pending.
- Added real M1 adapter/authenticated HTTP integration tests, PDF parser regressions, evidence-scope/hash tests, synthetic realism tests, and a production-context factory regression.

**Files modified**
- `backend/leak_intelligence/README.md`, `benchmark.py`, `brain/orchestrator.py`, `fingerprints.py`, `ingestion.py`, `investigator.py`, `simulator.py`
- `tests/leak_intelligence/test_attribution.py`, `test_brain_e2e_and_security.py`, `test_exposure.py`, `test_forensic_integration.py`, `test_ingestion.py`, `test_matching.py`, `test_phase1_adversarial.py`, `test_uncertainty.py`
- `docs/HANDOFF.md`

**Tests / verification**
- Member 3 suite: `pytest -q tests\leak_intelligence` -> 70 passed, 0 skipped, 0 failed.
- Full suite: `pytest -q` -> 319 passed, 21 skipped, 4 failed, 1 warning. Two M1-owned tests still expect the pre-integration state (no M3 factory and HTTP 501); two M1-owned filesystem-mode tests fail on Windows permission-bit reporting. M1-owned files/tests were not changed.
- Shared schema check: `python -m backend.schemas.export --check` -> schemas and fixtures up to date.
- Synthetic benchmark: 14 scenarios, 3,000 questions, 1,500 papers; measured scores were perfect on this generated set (mean latency 147.53 ms). These figures are not real-world accuracy or calibration evidence.
- `git diff --check` passed.

**Outstanding integration dependencies / blockers**
- M1: update the two stale forensic integration tests; wire authenticated GhostBrain routes to a context-bound adapter using M1's `IncidentStore`, restricted `EvidencePort`, verified release/audit snapshots, and authenticated actor. GhostBrain routes remain unimplemented.
- M1: equivalent Windows resource limits for PDF parsing are not provided by the current POSIX `resource`-based worker. OCR is not provided.
- M3: current M1 `ForensicInputs` does not provide signed-assignment-proof verification; assignment exposure remains advisory. Heuristic posterior-shaped contract fields remain uncalibrated and need an M1-owned shared-schema proposal.
- No shared schemas, M1-owned code, API, dependencies, or Phase 4 files were changed.

**Exact next action:** M1 to update the stale integration tests and agree the authenticated GhostBrain service/route contract; M3 then implements the context-bound service against M1's incident and evidence ports. Do not start Phase 4 before that integration is complete.

---

## M1-G1 — Candidate-group allocation, simulation timing · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)

**Branch:** `m1/allocation-groups` (from `m1/forensic-integration`, `8a6fe41`). M2's branch `m2/paper-engine` and
`proposed_shared_changes.md` are **not on the remote**, so neither could be read or merged.

**Done**
- D036: optional `candidate_groups` at ingest (service + HTTP), validated, stored immutably (migration 4). The allocator
  keeps groups intact while randomising centre assignment and labels, and reports measured intra-centre overlap.
- D037: `test_simulation` failure "provisioning overran T" is a fixed-lead race (T set before ~28 s of provisioning;
  55 s lead). Lead is now 150 s (env `GHOST_SIM_LEAD_S`); `provisioning_s` is recorded and shown on failure.
- Full-size live HTTP ingestion test (500 centres / 3,000 questions / 1,500 papers / 500 groups, synthetic): passes in 7.8 s.

**Not done (needs M2's branch):** R03–R09 status changes (M2-owned; must ship with M2's tests or traceability fails).
Reconcile the field name/shape with `proposed_shared_changes.md`. Live HTTP ingestion of M2's real GhostForge output.

**Tests:** `.venv/bin/pytest -q` → 261 passed, 14 skipped, 0 failed (248 s).

---

## M3-P3 — GhostResponse incident response and recovery · 2026-12-10 · Member 3 (Pranav)

**Branch / commit:** `m3/ghostbrain` @ `5d50ebb123ebbae679673d09347f7d4cc5b5c573` (based on Phase 2 `825bd86`).

**What changed**
- Implemented GhostResponse in `backend/leak_intelligence/response/`:
  - `actions.py`: 11-state `ResponseActionState` lifecycle, `ActionTier` classification, durable SQLite `ResponseStore` with append-only history and replay-protected `used_approvals`.
  - `authorization.py`: `AuthorizationGateway`, `ApprovalToken`, `FailClosedApprovalVerifier` (default), `SimulatedApprovalVerifier` (tests), binding approvals to required role, incident/exam/action/targets/assessment_version/policy/commitment/expiry + separation of duties.
  - `playbooks.py`: deterministic playbooks for camera alert, pre-release access, suspected leak, insider correlation, audit failure, and fabricated/insufficient leaks.
  - `execution.py`: `ActionExecutor` with per-action concurrency lock, notification/mask flood limits, reconciliation of uncertain adapter outcomes before retry, and `FailClosedExecutionAdapter` / `SimulatedExecutionAdapter`.
  - `recovery.py`: read-only `RecoveryPlanner` evaluating candidate alternatives, validating the complete multi-centre proposal with `FairnessVerifier` (`<= 0.5` spread), and checking online/offline redistribution without mutating assignments.
  - `service.py`, `__init__.py`: `GhostResponseService` and `make_ghostresponse()`.
- Security review fixed three verified issues: required approver role was not enforced; generic adapter exceptions could be retried without reconciliation; and multi-centre alternatives were only fairness-checked as isolated swaps.
- Added focused regressions for approval role/target/policy binding, replay prevention, uncertain generic adapter outcomes, complete proposed-set fairness, frozen assignment gating, durable history across restart, and fail-closed paper-release/account-revocation/exam-cancellation actions.
- The full suite also covers fail-closed adapters, simulated execution labeling, offline feasibility, unchanged assignments, and no individual-guilt inference.

**Files modified / added**
- `backend/leak_intelligence/response/*` (7 files), `backend/leak_intelligence/README.md`, `tests/leak_intelligence/test_response_*.py` (3 files), `docs/HANDOFF.md`.

**Test commands:** `.venv\Scripts\pytest.exe -q tests\leak_intelligence\test_response_actions_auth.py tests\leak_intelligence\test_response_recovery.py tests\leak_intelligence\test_response_e2e.py`; `.venv\Scripts\pytest.exe -q`; `.venv\Scripts\python.exe -m backend.schemas.export --check`
**Result:** Targeted GhostResponse tests: 14 passed. Full suite: 95 passed, 28 skipped, 0 failed (1 existing Starlette/httpx deprecation warning). Shared schemas and fixtures up to date.

**Blockers / Integration dependencies (for M1 & M2)**
- M1: wire `ApprovalVerifier` (cryptographic/trustee approval), `ActionExecutionAdapter` (notifications/session/masking/authority execution), `ExamDataProvider` (assignments + release records), `ReadOnlyAuditAdapter`, and encrypted `EvidenceStoreAdapter`.
- M2: wire `FairnessVerifier` implementation into `make_ghostresponse(..., fairness_verifier=...)`.
- Assignment authenticity is not cryptographically verified by `RecoveryPlanner`; until M1's `ExamDataProvider` verifies the signed Merkle commitment, recovery recommendations remain advisory and require external M1 recommitment.
- PDF parser dependency (`pypdf`) still pending M1 approval.

**Exact next action:** M1 to provide cryptographic approval and signed-assignment verification adapters; then proceed to Phase 4 integration planning. Phase 4 was not started in this milestone.

---

## M3-P2 — GhostBrain security intelligence orchestrator · 2026-12-10 · Member 3 (Pranav)

**Branch / commit:** `m3/ghostbrain` (following Phase 1 `2b8616f`).

**What changed**
- Phase 1 targeted security review & fixes:
  - `fingerprints.py`: clarified that `paper_sha256` matches canonical `question_ids` content hash only (no Ed25519 signature verification).
  - `attribution.py`: tightened 2-way tie abstention threshold (`diff < 0.10` and `top < 0.55`) so heavily overlapping tied papers produce `INCONCLUSIVE`.
  - Added `tests/leak_intelligence/test_phase1_adversarial.py`.
- Implemented GhostBrain headless orchestrator in `backend/leak_intelligence/brain/`:
  - `events.py`, `gateway.py`, `evidence.py`, `storage.py`, `incidents.py`, `correlation.py`, `audit.py`, `risk.py`, `policy.py`, `orchestrator.py`, `__init__.py`.
- Added 18 new tests across `test_phase1_adversarial.py`, `test_brain_events.py`, `test_brain_incidents.py`, `test_brain_correlation.py`, `test_brain_risk_policy.py`, and `test_brain_e2e_and_security.py` (including a 9-step simulated camera + anonymous leak E2E scenario surviving SQLite restart).

**Files modified / added**
- `backend/leak_intelligence/fingerprints.py`, `backend/leak_intelligence/attribution.py`, `backend/leak_intelligence/README.md`, `backend/leak_intelligence/brain/*`, `tests/leak_intelligence/test_phase1_adversarial.py`, `tests/leak_intelligence/test_brain_*.py`, `docs/HANDOFF.md`.

**Test command:** `.venv/Scripts/pytest.exe -q`, `.venv/Scripts/python.exe -m backend.schemas.export --check`, `.venv/Scripts/python.exe -m backend.leak_intelligence.benchmark`
**Result:** 81 passed, 28 skipped, 0 failed (47/47 Member 3 tests passed). Schemas and fixtures up to date. Phase 1 benchmark regression: 14 cases on 3,000 Qs / 1,500 papers passed.

**Blockers / Integration dependencies (for M1)**
- Wire `make_ghostbrain()` into `backend/api` with authenticated `CallerContext`, `ExamDataProvider` (M2 bank/papers + M1 assignments/release records), `ReadOnlyAuditAdapter` (`AuditLog`), and encrypted `EvidenceStoreAdapter` (`FailClosedProductionEvidenceStore` fails closed until configured).
- PDF parser dependency (`pypdf`) still pending M1 approval.

**Exact next action:** Phase 3 — M1 API/service wiring + M3 GhostResponse / recovery integration.

---

## M3-P1 — GhostTrace core forensic intelligence engine · 2026-12-10 · Member 3 (Pranav)

**Branch / commit:** `m3/ghostbrain` (branched from `main` @ `9c89fa3`).

**What changed**
- Implemented Member 3's GhostTrace Phase 1 engine in `backend/leak_intelligence/`:
  - `ingestion.py`: secure evidence ingestion (raw text, structured items, PDF bytes/local path with magic-byte check, path-traversal prevention, size/page/count limits, SHA-256 pre-normalization hashing, deduplication; fail-closed `UnconfiguredPdfParserAdapter` for PDFs).
  - `normalization.py`: question extraction & normalization preserving math operators, numbers, and negations; semantic-flip detection.
  - `matching.py`: `QuestionBankIndex` with exact SHA-256 lookup, inverted token retrieval, RapidFuzz reranking, one-to-one matching, and decoy/unmatched separation.
  - `fingerprints.py`: claimed vs observed vs `canonical_sha256`-verified paper fingerprint checks and conflict detection.
  - `attribution.py` & `uncertainty.py`: inverse-frequency weighting, LCS order concordance, bounded mixed-source search (<=3 papers with complexity penalty), setter-memory concentration, dependence-dampened softmax posteriors, Beta-Binomial credible intervals, and unknown/fabricated baselines.
  - `exposure.py` & `reporting.py`: potential paper/centre exposure without mutating assignments, `LeakReport` + `ForensicEvidenceBundle` + `redact_for_centre()`.
  - `investigator.py` & `__init__.py`: `GhostTraceInvestigator` + `make_investigator()` conforming to `ForensicInvestigator`.
  - `simulator.py` & `benchmark.py`: 16-scenario labeled synthetic leak simulator and held-out benchmark runner.
- Added 29 tests in `tests/leak_intelligence/` (`test_ingestion.py`, `test_matching.py`, `test_decoys.py`, `test_attribution.py`, `test_uncertainty.py`, `test_exposure.py`, `test_security.py`, `test_benchmark.py`).

**Files modified / added**
- `backend/leak_intelligence/*`, `tests/leak_intelligence/*`, `docs/HANDOFF.md`, `docs/TASKS.md`.

**Test command:** `.venv/Scripts/pytest.exe -q` and `.venv/Scripts/python.exe -m backend.leak_intelligence.benchmark`
**Result:** 63 passed, 28 skipped (requirements matrix R01–R28 pending M1 matrix update), 0 failed. Full-scale benchmark (3,000 Qs, 1,500 papers, 14 held-out cases): match F1=1.0, source top-1=1.0, mixed precision/recall=1.0, setter accuracy=1.0, fabricated rejection=1.0, mean latency=146.61 ms.

**Incomplete / Integration dependencies (for M1)**
1. Add approved PDF parser dependency (e.g., `pypdf`) to `backend/requirements.txt` if PDF text extraction is required in production.
2. Release records (actually decrypted/disseminated vs selected) are not in `CentreAssignment`; GhostTrace reports this as an explicit limitation.
3. Update `tests/requirements_matrix.py` and `docs/TESTING.md` to mark R19–R24 implemented (all mapped tests in `tests/leak_intelligence/` now exist and pass).

**Blockers:** None for M3 Phase 1.

**Exact next action:** Phase 2 — wire `make_investigator()` into `backend/api` (M1) and build GhostBrain incident orchestration on top of `GhostTraceInvestigator`.
## M1-F1 — Forensic integration support for M3 · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)

**Branch:** `m1/forensic-integration` (from `68bd00c`). M3's GhostTrace/GhostBrain code is on a teammate's
machine and is **not** in the repository. Nothing of M3's was implemented or modified.

**Implemented (M1-owned)**
- `pypdf==7.3.1` approved (D032); `backend/forensics/pdf_intake.py` + `_pdf_worker.py` sandboxed extraction.
- `backend/forensics/reader.py`: read-only (`mode=ro`) release evidence (issuance vs. confirmed decryption, D031) and
  verified, exam-scoped audit snapshots with checkpoint and blockchain statuses.
- `offline_client/server.py`: `PACKAGE_DECRYPTED` events now carry decrypt-evidence/v1 context (non-secret).
  Operator token required for release/export/connectivity/audit/sync (D035).
- `backend/forensics/vault.py` (GhostEvidence, D033), `incidents.py`, `integration.py` (ForensicContext,
  ForensicInputs, EvidencePort, GhostTraceAdapter, load_investigator/load_ghostbrain).
- API: forensic reads, early-access grants, evidence routes, `/leaks` (501 until M3), GhostBrain routes (501).
  Pre-release gating on `/forensics/{bank,papers,assignments}`. Dashboard adds `release_evidence`.
- Migration 3 (evidence, custody, incidents, early-access tables; append-only triggers).
- Docs: new `docs/FORENSIC_INTEGRATION.md`; DECISIONS D031–D035; INTEGRATION, API_CONTRACTS, THREAT_MODEL, TASKS, TESTING.

**Compatibility:** shared contracts unchanged (v1.1.0; schema export check passes). The token stays 99 B raw / 132 B Base64.
Existing API fields are preserved. Breaking for callers: local-server operator routes now need
`X-Operator-Token`, and pre-release investigator reads of question content now need a grant.

**Tests:** `.venv/bin/pytest -q` → 249 passed, 14 skipped, 0 failed (60 new in `tests/forensics/`, plus one
local-server auth test). Requirement statuses are unchanged: R19–R24 stay pending (M3).

**Deferred / blocked:** M3 factory wiring and the R19–R24 acceptance review need M3's branch. GhostBrain method
signatures need M3's interface. `LeakReport.score_kind` proposal is pending M3 agreement.

---

## M1-P4 — GhostChain, audit acceptance, docs · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)

**Branch:** `m1/security-release-integrity`. Commit: "Phase 4: GhostLedger contract, chain adapter, audit checkpoints".

**Implemented**
- `blockchain/contracts/GhostLedger.sol`, `hardhat.config.js`, `scripts/export_artifact.js`, `build/GhostLedger.json` (D030).
- `backend/integrity/chain.py` (web3 deploy/anchor/read; custom-error decoding); `GhostPaperSystem.verify_checkpoints`.
- Tests: `tests/integrity/test_chain.py` (real Hardhat node, 7), `tests/integrity/test_audit.py` (11),
  `tests/integration/test_compliance.py` (backend half of R28).
- Docs updated: ARCHITECTURE, THREAT_MODEL, API_CONTRACTS, TASKS, INTEGRATION, README, DECISIONS.
- `docs/evidence_simulation_report.json` contains measured output of a 500-centre run with a live Hardhat chain.

**Measured (500 centres, live Hardhat):** root anchored (tx status 1) and verified on chain; checkpoint
anchored (gas 49,533); online 400/400; offline 100/100; tokens 99/132 B; total 78.7 s.

**Verified natively:** uvicorn backend + `python -m time_service` from `trust_anchors.json`; exam
creation registers the epoch over HTTP. **Docker is not verified** beyond the Phase 1 backend image.

**Tests:** `.venv/bin/pytest -q` → 188 passed, 14 skipped (pending requirements of teammates + R28), 0 failed.
Implemented: R01 R02 R10–R18 R25–R27. Pending: R03–R09 (M2), R19–R24 (M3), R28 (M1+M4).

**Next (Phase 5):** wire M2/M3 factories, M4 frontend against the live API, R28 acceptance test,
docker compose with time_service and hardhat.

---

## M1-P3 — Selection, freeze, online/offline release, local exam server · 2026-12-10 · Member 1 (Claude Code, Opus 5.5)

**Branch:** `m1/security-release-integrity`. Commit: "Phase 3: selection, signed freeze, online/offline release, local exam server".

**Implemented**
- `backend/core/lifecycle.py`, `backend/core/system.py` (GhostPaperSystem orchestrator), migration 2 (append-only tables).
- `backend/integrity/selection.py` (blind A/B/C + committed fallback, D013), `paper_gate.py` (D023), `synthetic.py` (D024),
  `audit.py` (signed hash chains, sync, checkpoints), Merkle freeze with immutable signed root.
- `backend/api/main.py` — full /api/v1 surface with roles and centre-signed requests; `backend/core/compliance.py`.
- `offline_client/` — `edge.py` (offline bundle/token verification + decryption), `sms.py` (simulated SMS, QR),
  `server.py` (local exam server: sessions, safe shuffling, no-store, recovery, audit sync), CLI `python -m offline_client`.
- `scripts/simulate_release.py` (500-centre run), `scripts/run_disconnected.py` (socket-blocked runner).

**Measured (full simulation, synthetic papers):** 500 centres / 1,500 candidates / 500 frozen / 500 packages; freeze 10.5 s;
online 400/400; offline 100/100 in a network-blocked subprocess after the time service was stopped; tokens 99 B raw / 132 B Base64.

**Tests:** `.venv/bin/pytest -q` → 162 passed, 21 skipped, 0 failed (includes the ~100 s full-scale simulation).
Newly implemented: R01, R02, R10, R14, R15.

**Next:** Phase 4 — GhostChain (Hardhat + Solidity + web3 adapter), audit checkpoint anchoring, R17/R18 acceptance, docs.

---

## M1-P2 — Cryptographic security core · 2026-12-10 · Member 1 (agent: Claude Code, Opus 5.5)

**Branch:** `m1/security-release-integrity` (from `main` @ `9c89fa3`). Commit: "Phase 2: cryptographic security core".

**Implemented**
- `backend/security/primitives.py` — AES-256-GCM, X25519 (low-order rejection), HKDF-SHA256, Ed25519 with domain
  separation, length-prefixed SHA-256 commitments, PyCryptodome Shamir 3-of-5, sealing, strict Base64.
- `backend/security/keystore.py` — per-identity 0600 key files.
- `backend/security/package.py` — D008 provisioning (`provision_package`), verification, token assembly and
  authenticated decryption (`decrypt_package`, `decrypt_with_token`). See D015.
- `backend/release/trustee.py` — five independent trustees, sealed share storage, signed approvals bound to
  exam/root/T, coordinator-authenticated, approval- and Merkle-gated share release (D017).
- `backend/integrity/merkle.py` — domain-separated Merkle tree + proofs (used by trustees; full GhostLedger in Phase 4).
- `time_service/` — separate FastAPI process (`python -m time_service`), own storage + Ed25519 identity, immutable
  epochs, signed publish/reveal, own clock; `client.py` verifies against pinned key and fails closed (D016).
- Contract v1.1.0 (D014), matrix rendered from `tests/requirements_matrix.py` (`python -m tests.render_matrix`).

**Tests:** `.venv/bin/pytest -q` → 97 passed, 21 skipped, 0 failed. Requirements now implemented: R11, R12, R13,
R16, R25, R26, R27.

**Next:** Phase 3 — selection, lifecycle, signed Merkle freeze, online/offline release, local exam server, 500-centre simulation.
---

## M1-P1 — Foundation and shared contracts · 2026-12-10 · Member 1 (agent: Claude Code, Opus 5.5)

**Branch / commit:** `main` — "Phase 1: foundation and shared contracts" (initial commit).

**Starting state discovered:** local `/Users/apex/Projects/vertex` empty, not a git repo; remote
`sgtsujith141-wq/zero-day-vertechX` empty (no branches). Nothing to preserve.

**What changed**
- Directory structure per approved architecture; teammate dirs contain only `README.md`
  (+ `__init__.py` for backend packages) — no teammate code.
- Shared contracts v1.0.0 (`backend/schemas/models.py`): 17 models incl. the 11 required.
  Generated JSON Schemas (`backend/schemas/json/*.v1.json`) and synthetic fixtures
  (`tests/fixtures/*.json`) via `python -m backend.schemas.export`.
- Interfaces (`backend/core/interfaces.py`) for all 11 required services + `TimeReleaseService`, `AuditLog`.
- FastAPI app: `/health`, `/api/v1/schemas`, `/api/v1/schemas/{name}`. SQLite migrations
  (`schema_meta`, `audit_events`). Settings via `GHOST_*` env vars.
- Token byte-layout codec (`backend/schemas/token_codec.py`) — **layout only, no crypto**.
- Canonical JSON hashing helper (`backend/schemas/canonical.py`).
- Docs: README, AGENTS, CLAUDE, and all 12 `docs/*.md`. Dockerfile + docker-compose (backend only).

**Test command:** `.venv/bin/pytest -q` and `.venv/bin/python -m backend.schemas.export --check`
**Result:** 34 passed, 28 skipped (R01–R28 all pending), 0 failed. Generated files up to date.
Live smoke test: `uvicorn` → `GET /health` returned `{"status":"ok",...,"db_migration":1}`.

**Not verified:** `docker compose up` — Docker is not installed on this machine.

**Incomplete (by design, Phase 1 scope):** no paper generation, fairness, selection, encryption,
Shamir, trustee approvals, time service, release, offline client, Merkle/audit, blockchain,
forensics, dashboard or compliance logic. All requirements pending.

**Blockers**
1. Team review of contracts and the proposed key schedule (D008) is required before Phase 2 crypto.
2. Environment note: on this Mac (x86_64 Python 3.12) plain `pip install` tried to build
   `cryptography` from source and failed; `pip install --prefer-binary` works (docs updated).

**Exact next actions**
- **M1:** after review sign-off on D008, implement `backend/security` (keys, HKDF/AES-GCM package
  encryption, Shamir 3-of-5 + commitments) and `time_service` with tests R11–R13, R16, R26, R27.
- **M2:** create `tests/paper_engine/`, build the synthetic bank (R03, R04), then `PaperGenerator`
  + `FairnessVerifier` in `backend/paper_engine/` against `backend/core/interfaces.py`.
- **M3:** create `tests/leak_intelligence/` with a leak simulator using `tests/fixtures/question.json`
  format, then `ForensicInvestigator` producing `LeakReport`.
- **M4:** scaffold Vite+React+TS+Tailwind in `frontend/`, generate TS types from
  `backend/schemas/json/`, build views on `tests/fixtures/*.json`.
