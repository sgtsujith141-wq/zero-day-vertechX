# M1 ↔ M4 Integration Handoff & Joint Runbook

## 1. Publication & Baseline Summary
- **Published Frontend Branch**: `m4/aegis-frontend`
- **Approved Frontend Commit (Published)**: `bbcc4bb07591ff8c9b97d47973a0c0a3a794fa3c` (`bbcc4bb`)
- **Remote Repository**: `https://github.com/sgtsujith141-wq/zero-day-vertechX.git`
- **Pre-Publication Security Audit**: Passed (`ZERO_REAL_SECRET_PATTERNS_FOUND` across `origin/main..bbcc4bb`; zero `.env`, SQLite/WAL, `node_modules`, `dist`, or screenshot artifacts tracked).
- **Inspected Backend Baseline**: `origin/m1/phase5-m3-integration @ 3711c36` (`schema v1.1.0` / `forensic-1.0.0`, GhostForge `papers:generate` + `analytics/papers` `D045`, GhostBrain 10 HTTP routes `D047`).
- **Inspected M3 + Schema Baseline**: `origin/m3/ghostbrain @ 8acabde` (includes `m1/schema-v1.2.0 @ 28aac11` `D046` explicit `score_kind` + `HeuristicScore` / `CalibratedPosterior`, `docs/SCHEMA_V1_2_MIGRATION.md`).

---

## 2. Schema v1.2.0 (`8acabde`) Compatibility Summary
Inspected directly from `origin/m3/ghostbrain:docs/SCHEMA_V1_2_MIGRATION.md` & `backend/schemas/json/LeakReport.v1.json`:
- **Breaking Change**: `schema_version` bumps from `"1.1.0"` to `"1.2.0"` across all 19 contract schemas (`extra="forbid"`, rejecting `v1.1.0` payloads once merged).
- **`LeakReport`, `PaperAttribution`, `SetterAttribution` Changes**:
  - Removed flat `posterior` & `credible_interval` in favor of required `score_kind: "heuristic_score" | "calibrated_posterior"`.
  - Added `HeuristicScore { value, method, calibration_status: "uncalibrated" }` (zero percentage/probability/CI bar!).
  - Added `CalibratedPosterior { probability, credible_interval, credible_level, calibration_reference }` (only allowed with held-out calibration).
- **Frontend Readiness**:
  - `GhostTracePage.tsx` and `frontendProposals.ts` ALREADY distinguish `scoreKind: 'heuristic_score'` (rendering `heuristic` + `"Uncalibrated ranking signal (not statistical proof)"`) vs `'calibrated_posterior'` without fabricating credible intervals.
  - `httpServices.ts` decodes `score_kind` cleanly on live responses.
  - **Migration Pending**: Once M1/M3 merge `v1.2.0` JSON Schemas onto the integration branch, M4 will run `cd frontend && npm run generate:contracts` to regenerate `src/types/generated/schemas/*.ts` and bump outgoing request `schema_version` literals to `"1.2.0"`. Zero manual edits to `backend/schemas/`.

---

## 3. Ownership Boundaries & Blockers
- **Member 1 Owns**: Central `/api/v1/auth/*` institutional authentication, `/api/v1/exams/{id}/setter/*` authoring routes, central candidate roster `/api/v1/exams/{id}/centres/{c}/candidates`, trustee/superintendent Ed25519 custody/signing flows, and R28 compliance evaluation.
- **Member 4 Owns**: React/TypeScript UI (`6` user types: Central Authority, Exam Trustee, Centre Superintendent, Question Setter, Investigator, Candidate + restricted Maintenance UI), `httpServices.ts` adapters, `ExamConsoleAdapter`, `AnswerOperationQueue`, Electron `GhostShield` client, startup/test docs, and joint E2E verification.
- **Known Integration Blockers**:
  1. Institutional auth login/OTP/session/reauth endpoints (`/api/v1/auth/*` -> `docs/AUTH_API_CONTRACT.md`).
  2. Question Setter authoring endpoints (`/api/v1/exams/{id}/setter/*` -> `docs/SETTER_API_CONTRACT.md`).
  3. Central Candidate Roster endpoints (`/api/v1/exams/{id}/centres/{c}/candidates` -> `docs/CANDIDATE_ROSTER_API_CONTRACT.md`).
  4. Merging `m1/schema-v1.2.0` (`28aac11`) + `m3/ghostbrain` (`8acabde`) + `m1/phase5-m3-integration` (`3711c36`) before live `LeakReport` testing.

---

## 4. Exact Reproducible Startup Commands

### A. Central Backend (`3711c36`)
```bash
# Prerequisites: Python 3.12+
cd /Volumes/T7\ Shield/01-Development/vertex/zero-day-vertechX-aligned
python3.12 -m venv .venv
.venv/bin/pip install --prefer-binary -r backend/requirements-dev.txt

# Environment (create local .env, never commit secrets)
# GHOST_DATA_DIR=./data  GHOST_CORS_ORIGINS='["http://localhost:5173"]'

# 1. Start Central FastAPI API (creates data/central/api_tokens.json & trust_anchors.json on first boot)
.venv/bin/uvicorn backend.api.main:app --port 8000
# Health check: curl http://127.0.0.1:8000/health

# 2. Start Independent Time-Release Service
.venv/bin/python -m time_service --port 8100 --data-dir data/time_service \
  --authority-public-file data/central/trust_anchors.json
```

### B. Local Examination Server (`offline_client/server.py`, per centre)
```bash
# Prerequisite: centre Ed25519 credential & distributed bundle JSON from freeze/distribute
.venv/bin/python -m offline_client keygen --centre-id C001 --out data/c001_cred.json --public-out data/c001_pub.json
.venv/bin/python -m offline_client serve \
  --bundle data/bundles/C001.bundle.json \
  --credential data/c001_cred.json \
  --data-dir data/local_c001 \
  --central-url http://127.0.0.1:8000 \
  --port 8200
# Local server URL: http://127.0.0.1:8200/local/v1/status
# Writes 0600 operator token to data/local_c001/operator_token
```

### C. Frontend Browser (`m4/aegis-frontend`)
```bash
# Prerequisites: Node.js 20+ LTS & npm
cd /Volumes/T7\ Shield/01-Development/vertex/zero-day-vertechX-aligned/frontend
npm ci

# Mock Mode (standalone demonstration — default)
VITE_DATA_MODE=mock npm run dev
# Opens http://localhost:5173

# Live Mode (connected to Central API; point VITE_API_BASE_URL to :8000 or :8200 per console test)
VITE_DATA_MODE=live VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
```

### D. Electron Desktop Client (`GhostShield`, macOS verified)
```bash
cd /Volumes/T7\ Shield/01-Development/vertex/zero-day-vertechX-aligned/frontend
npm run electron:compile    # Compiles TypeScript Electron main/preload -> dist-electron/
npm run electron:launch     # Builds dist/ + launches protected desktop window
npm run electron:smoke      # Automated headless-style macOS WindowServer protection + IPC check
```

---

## 5. Joint M1–M4 Integration Runbook (20 Steps)
1. Merge/checkout agreed consolidated M1 + M3 (`v1.2.0`) backend branch and regenerate frontend contract types via `npm run generate:contracts`.
2. Start `.venv/bin/python -m time_service --port 8100` and `.venv/bin/uvicorn backend.api.main:app --port 8000`; confirm `GET /health` returns `200 OK`.
3. Provision synthetic test identities & extract temporary `<ADMIN_BEARER_TOKEN>`, `<INVESTIGATOR_BEARER_TOKEN>`, and `<OPERATOR_TOKEN>` per `TEST_CREDENTIALS_PROVISIONING.md`.
4. Launch `offline_client serve` on `:8200` for synthetic test centres `C001` & `C002`.
5. Start frontend in live mode (`VITE_DATA_MODE=live VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev`).
6. Verify institutional authentication (`AUTH_API_CONTRACT.md`): OTP challenge, role-mismatch rejection, session timeout, logout cache wipe.
7. Verify role & centre isolation (`C001` vs `C002`, `S01` vs `S02`, `Candidate` 403 on admin/forensic routes).
8. Verify Question Setter authoring (`SETTER_API_CONTRACT.md`): quota 75 check, draft edit, submit, finalize lock.
9. Verify GhostForge (`POST /papers:generate`, 95s single-flight lock + elapsed timer) and Fairness (`GET /analytics/papers`, spread ≤ 0.50).
10. Verify candidate-group allocation (`POST /allocation`), blind A/B/C selection (`POST /selection/{c}`), and assignment freeze (`POST /assignments:freeze`).
11. Verify trusted Trustee 3-of-5 Ed25519 signatures and Centre Superintendent Ed25519 header verification.
12. Verify encrypted package distribution (`POST /distribute`, `GET /packages/{c}`) and pre-release non-decryption.
13. Verify scheduled release: premature `POST /release/{c}` returns `409`, post-T succeeds (`online` & `offline-token?qr=true`).
14. Verify Candidate provisioning (`CANDIDATE_ROSTER_API_CONTRACT.md`) and exam console delivery (`POST /local/v1/sessions`, `GET /paper`, `PUT /responses`, `POST /submit`).
15. Verify offline disconnection, local queuing (`AnswerOperationQueue`), reconnection, and `POST /local/v1/sync` + `POST /audit/sync`.
16. Verify GhostEvidence upload (`ok`, `ocr_required`, `rejected`), SHA-256 `:verify`, custody log, `?purpose=` content retrieval, GhostTrace `v1.2.0` (`heuristic_score`), and GhostBrain D047 correlation (`403 pre_release_restricted` without grant).
17. Verify GhostResponse D047 advisory review (`accepted` / `rejected` / `needs_more_evidence`) confirming `executed: false`.
18. Verify GhostLedger commitment root, Merkle proof verification, audit chain verification, and honest blockchain unavailability handling.
19. Verify Compliance R01–R28 backend measurements and complete coordinated R28 acceptance.
20. Log regressions in `FRONTEND_COMPLETION_CHECKLIST.md` before final polish.

## Live deployment integration (M1, 2026-12-10, D050)

M1 wired the live mode under the integration mandate. Rahul: please review.
- **Real-API views:** `src/features/live/*`, built only from the existing shared components.
- **Client code:** `src/services/live/*` (fetch, hooks, auth).
- **Routing:** `AppRouter` picks the live view when `/runtime-config.json` says `data_mode: live`. The mock pages are untouched for the design build.
- **Disabled in live mode:** the demo panel, drawer and account directory. The legacy service registry throws.
- **Shown as not implemented:** GhostID, GhostOptics, GhostMark, user management and diagnostics.
- **Acceptance:** `playwright.live.config.ts` + `e2e-live/` (R28) run against a live backend.
- **Deployment and the rehearsal:** docs/DEPLOYMENT.md.
