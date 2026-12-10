# Handoff log

Newest entry first. Every milestone appends an entry (see `AGENTS.md` §5).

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
