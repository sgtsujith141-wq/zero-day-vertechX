# Frontend integration — inventory and gap checklist (M1 ↔ M4)

Baseline: `m1/final-integration` (from `m3/ghostbrain` @ `8acabde`), **contract v1.2.0** (D046, migration complete, D048).
Frontend design is M4's (Rahul). This document changes no frontend code and proposes no endpoint as implemented unless it exists.
Inventory generated from the live FastAPI route tables (central, centre-local, time service), 2026-12-10. Every contract object carries `schema_version: "1.2.0"`; v1.1.0 payloads are rejected (422).

## 1. Authentication that exists today

| Surface | Mechanism | Who holds the credential | Browser-safe? |
|---|---|---|---|
| Central, role routes | `Authorization: Bearer <token>`. One static token per role (`admin`, `operator`, `investigator`) in `data/central/api_tokens.json` (0600, generated at first start) | Server operator | **Demo only.** There are no user accounts, logins, sessions, expiry or revocation. A token pasted into the browser is a long-lived shared secret. |
| Central, centre routes | Ed25519 request signature: headers `X-Centre-Id`, `X-Centre-Nonce`, `X-Centre-Issued-At`, `X-Centre-Signature` (single-use nonce) | Centre credential file (private key) on the centre machine | **No.** The centre private key must never reach a browser. The centre-local server signs for the centre. |
| Central, trustee approval | The body is a `TrusteeApproval` carrying its own Ed25519 signature (the signature is the authorisation) | Trustee key | Only if signing happens client-side with a key the trustee holds (see §4 gap G3). |
| Central, superintendent selection | `POST /selection/{centre}` body `{label, signature_b64}`, Ed25519 by the **centre** key over `selection_message(exam, centre, label, label_commitment)` | Centre key | **No**, same as centre routes (see gap G4). |
| Centre-local, staff routes | `X-Operator-Token` (per-centre, `<data-dir>/operator_token`, 0600) | Centre staff | Demo-acceptable on the isolated LAN. Same shared-secret limits. |
| Centre-local, candidate routes | `POST /local/v1/sessions {candidate_id, pin}` (scrypt-checked roster). Returns the session id used in the path | Candidate | Yes. The session id is the credential, so keep it in memory and never in a URL that gets logged. |
| Unauthenticated | Transparency/public routes (marked **public** below) | — | Yes, by design. They return no question content, no paper↔centre mapping and no setter mapping. |

## 2. Endpoint inventory

States: `DRAFT → GENERATED → SELECTED → FROZEN → DISTRIBUTED → RELEASE_READY → RELEASED → CLOSED`.
Request schemas are Pydantic models (`backend/api/main.py`, `backend/schemas/models.py`); JSON Schemas are served at `GET /api/v1/schemas/{name}`.
Errors are `{detail, code}`.

### 2.1 Central API (`uvicorn backend.api.main:app`, :8000)

| Method & path | Auth | Request | Response (key fields) | Required state |
|---|---|---|---|---|
| GET `/health` | public | — | `{status, db_migration, …}` | any |
| GET `/api/v1/schemas`, `/api/v1/schemas/{name}` | public | — | schema names / JSON Schema | any |
| GET `/api/v1/trust-anchors` | public | — | authority, time-service and trustee public keys | any |
| GET `/api/v1/centres` | public | — | `[Centre]` (public keys, connectivity flag) | any |
| POST `/api/v1/centres` | admin | `Centre` (public record from `offline_client keygen --public-out`) | registered centre | any |
| POST `/api/v1/exams` | admin | `{exam_id: EX-…, release_at: UTC Z}` | exam summary | creates DRAFT |
| GET `/api/v1/exams/{exam}` | public | — | `{exam_id, release_at, state, data_source, time_commitment, centre_status{}}` | any |
| GET `/exams/{exam}/readiness` | public | — | boolean checklist (frozen, distributed, quorum…) | any |
| POST `/exams/{exam}/papers:generate` | admin | `{seed}` | GhostForge generation + ingest result | DRAFT |
| POST `/exams/{exam}/papers:ingest` | admin | `IngestIn{bank, papers, fairness_report, candidate_groups?}` | gate result | DRAFT → GENERATED |
| POST `/exams/{exam}/papers:synthetic` | admin | — | synthetic fixtures (labelled SYNTHETIC) | DRAFT → GENERATED |
| GET `/exams/{exam}/analytics/papers` | public | — | aggregate measured paper analytics (no membership) | GENERATED+ |
| POST `/exams/{exam}/allocation` | admin | — | allocation summary (commitments only) | GENERATED |
| GET `/exams/{exam}/selection/{centre}` | centre-signed (`selection_view`) | — | `{options:[A,B,C], label_commitment, allocation_commitment, …}` | GENERATED, SELECTED |
| POST `/exams/{exam}/selection/{centre}` | body signature (centre key) | `{label, signature_b64}` | recorded selection | GENERATED |
| POST `/exams/{exam}/selection:finalize` | admin | — | `{selected, superintendent, fallback}` | GENERATED → SELECTED |
| POST `/exams/{exam}/assignments:freeze` | admin | — | `AssignmentCommitment` | SELECTED → FROZEN |
| GET `/exams/{exam}/assignments/commitment` | public | — | Merkle root, counts | FROZEN+ |
| POST `/exams/{exam}/assignments:verify-proof` | public | `AssignmentProof` | `{valid}` | FROZEN+ |
| GET `/exams/{exam}/assignments:verify` | admin, investigator | — | full tree re-verification | FROZEN+ |
| GET `/exams/{exam}/assignments/{centre}/proof` | centre-signed (`proof`) | — | that centre's proof | FROZEN+ |
| POST `/exams/{exam}/chain:anchor` | admin | — | anchor tx / status | FROZEN+ (chain optional) |
| GET `/exams/{exam}/chain` | public | — | chain verification | any |
| POST `/exams/{exam}/distribute` | admin | — | bundles written to `data/distribution/{exam}/` | FROZEN → DISTRIBUTED |
| GET `/exams/{exam}/packages/{centre}` | centre-signed (`package`) | — | that centre's encrypted bundle | DISTRIBUTED+ |
| GET `/exams/{exam}/approvals/statement` | public | — | what trustees sign (`merkle_root_sha256, release_at, num_assignments`) | FROZEN+ |
| GET `/exams/{exam}/approvals` | public | — | `{approvals, valid_trustees, quorum_reached, required:3}` | any |
| POST `/exams/{exam}/approvals` | trustee signature in body | `TrusteeApproval` | `{accepted, duplicate, …}` | DISTRIBUTED → RELEASE_READY at quorum |
| POST `/exams/{exam}/release/{centre}` | centre-signed (`release`) | — | online release token (time-locked) | RELEASE_READY/RELEASED, after T |
| POST `/exams/{exam}/release/{centre}/offline-token` | operator, admin | — | offline token (SMS/QR text) | RELEASE_READY/RELEASED, after T |
| GET `/exams/{exam}/releases` | admin, investigator | — | issued releases | any |
| POST `/exams/{exam}/audit/sync` | centre-signed (`audit_sync`) | `{events:[AuditEvent]}` (≤10 000) | accepted/duplicate counts | any |
| GET `/exams/{exam}/audit` | admin, investigator | — | audit chains | any |
| POST `/exams/{exam}/audit:checkpoint` | admin | `{chain_id}` | checkpoint | any |
| GET `/exams/{exam}/dashboard` | public | — | exam, centres{registered, offline_at_release, by_status}, selection, assignments, approvals, releases, release_evidence, chain, audit, incidents (counts) | any |
| GET `/exams/{exam}/compliance` | public | — | requirement status; live-provenance gated (D041) | any |
| POST `/exams/{exam}/close` | admin | — | CLOSED | — |
| Forensics: GET `/forensics/papers`, `/forensics/bank`, `/forensics/assignments` | investigator; before release, `X-Forensic-Grant` | — | protected content | post-release, or grant |
| POST `/forensics/early-access` | admin | `{incident_id, reason, minutes≤240}` | grant (incident-scoped, expiring) | any |
| GET `/forensics/release-evidence`, `/forensics/audit-snapshot`, `/forensics/checkpoints` | admin, investigator | — | evidence summaries | any |
| Evidence vault: POST `/evidence`; GET `/evidence`, `/evidence/{id}`, `/evidence/{id}/custody`; POST `/evidence/{id}:verify` | investigator (upload); investigator, admin (read metadata) | raw bytes + `X-Declared-Media-Type`, `X-Original-Name` | metadata, custody, integrity | any |
| GET `/evidence/{id}/content` | investigator | — | original bytes (`no-store`) | any |
| POST `/exams/{exam}/leaks` | investigator (+grant pre-release) | `LeakSubmission` | GhostTrace `LeakReport` | — |
| GhostBrain (10 routes, D047) | see `docs/API_CONTRACTS.md` "GhostBrain" | | recommendations advisory, `executed:false` | — |

### 2.2 Centre-local exam server (`python -m offline_client serve`, default :8200)

No CORS (intentional). Every response is `Cache-Control: no-store`.

| Method & path | Auth | Request | Response | Precondition |
|---|---|---|---|---|
| GET `/local/v1/status` | public (LAN) | — | `{exam_id, centre_id, release_at, paper_in_memory, previously_released, connectivity, unsynced_audit_events, merkle_root, sessions}` | — |
| POST `/local/v1/release` | operator | `{token, channel: manual\|sms\|qr}` | `{released, paper_id, questions, channel}` | token valid, after T |
| POST `/local/v1/release/online` | operator | — | same; fetches token from central with the centre signature | online, after T |
| POST `/local/v1/sessions` | candidate | `{candidate_id, pin(6 digits)}` | `{session_id, resumed}` | roster in bundle |
| GET `/local/v1/sessions/{sid}/paper` | session | — | `{candidate_id, questions (per-candidate shuffled), marks_per_question}` | released |
| PUT `/local/v1/sessions/{sid}/responses` | session | `{question_id: Q####, display_label: A-D\|null}` | saved | not submitted |
| POST `/local/v1/sessions/{sid}/submit` | session | — | `{answered}` | — |
| GET `/local/v1/responses` | operator | — | responses (original labels) | — |
| POST `/local/v1/connectivity` | operator | `{online}` | `{online}` | — |
| GET `/local/v1/audit` | operator | — | local audit events | — |
| POST `/local/v1/sync` | operator | — | sync result (pushes audit to central) | online |

### 2.3 Time service (`python -m time_service`, :8100)
GET `/v1/health`, GET `/v1/identity`, POST `/v1/epochs` (central only), GET `/v1/epochs/{exam}`, GET `/v1/epochs/{exam}/reveal` (after T only).
**The frontend never calls it.** Central pins its identity.

## 3. Pages → endpoints

"Exists" means the endpoint is implemented and tested. "Missing" means no backend support today.

| Page / dashboard | Endpoints | Auth | State | Exists | Missing |
|---|---|---|---|---|---|
| Public transparency / landing | `exam`, `readiness`, `dashboard`, `chain`, `approvals`, `assignments/commitment`, `assignments:verify-proof`, `trust-anchors`, `compliance` | public | any | all | **G7** list of exams (`GET /api/v1/exams` does not exist; the UI needs the exam id) |
| Admin — exam setup | POST `exams`, POST `centres`, `papers:generate` / `papers:ingest` / `papers:synthetic`, `analytics/papers` | admin token | DRAFT→GENERATED | all | G1 login; G6 setter workflow |
| Admin — lifecycle controls | `allocation`, `selection:finalize`, `assignments:freeze`, `chain:anchor`, `distribute`, `audit:checkpoint`, `close`, `readiness` | admin token | per §2.1 | all | **G8** a machine-readable "next allowed actions" (the UI must hard-code the state table in §2.1) |
| Trustee approval | GET `approvals/statement`, GET/POST `approvals` | signature in body | DISTRIBUTED+ | verification | **G3** no browser/CLI signer for real trustees |
| Superintendent selection | GET/POST `selection/{centre}` | centre signature | GENERATED | central side | **G4** no centre-local route that signs the selection |
| Centre operator console (local) | `status`, `release`, `release/online`, `connectivity`, `sync`, `audit`, `responses` | X-Operator-Token | released after T | all | G2 operator login |
| Offline token issue (central operator) | `release/{centre}/offline-token` | operator/admin token | after T | yes | — |
| Candidate exam (local) | `sessions`, `sessions/{sid}/paper`, `responses`, `submit` | PIN → session | released | all | **G5** real candidate provisioning |
| Centre monitoring (central) | `dashboard.centres.by_status`, `exam.centre_status`, `releases`, `audit` | public/admin | any | per-centre status and release record | **G9** per-centre last-seen / last-sync time and pending event counts |
| Investigator — evidence | evidence vault routes | investigator | any | all | — |
| Investigator — GhostTrace | `leaks` | investigator (+grant) | post-release or grant | yes | — |
| Investigator — GhostBrain | 10 routes (D047) | investigator / admin (redacted) | post-release or incident grant | yes | M4 sign-off on `assessments`, `hypotheses`, `security-events` |
| Admin — early access | `forensics/early-access` | admin | pre-release | yes | — |

## 4. Gap checklist (actual findings)

| # | Area | Finding (inspected code) | Proposed owner | Safe direction (not implemented) |
|---|---|---|---|---|
| G1 | Unified role-based auth | Only three static role tokens (`role()` in `backend/api/main.py`). There are no users, no `trustee`/`superintendent`/`setter`/`candidate` roles on central, no login, no expiry. | M1 | Server-side login issuing short-lived session tokens bound to a role and user id, reusing the existing `role()` dependency shape. Identity is still never taken from request bodies. Needs a team decision before building. |
| G2 | Session management | None on central. Local candidate sessions exist (DB-backed, resumable). Operator uses a static header token. | M1 | Use the same mechanism as G1 for central; leave local operator as-is for the demo, documented as LAN-only. |
| G3 | Trustee signing | Verification is complete (`submit_approval`, `valid_approvers`). Trustee **private keys live server-side** (`data/trustees/T{i}`) and `GhostPaperSystem.trustee_sign` is a demo convenience with **no HTTP route**. | M1 | A trustee CLI (`python -m …trustee sign`) using the existing `Trustee.approve`, run on the trustee's own machine. Do NOT add an HTTP "sign as trustee N" route: it would bypass the 3-of-5 trust model. A browser signer would need WebCrypto Ed25519 with a trustee-held key. |
| G4 | Superintendent signing | Central accepts and verifies a centre-key signature over `selection_message`. Only `scripts/simulate_release.py` produces one; the **local server has no selection route**. | M1 (local server) | Add `POST /local/v1/selection {label}` (operator-auth) that fetches options and signs with the centre credential **inside the local server**, then posts to central. The key never reaches the browser. |
| G5 | Candidate provisioning | Rosters are **synthetic** (`_synthetic_roster`). Admit cards with PINs are written in plaintext to `data/distribution/{exam}/{centre}.admit_cards.SYNTHETIC.json`. There is no import of a real roster and no API. | M1 | Roster import (admin) that stores only scrypt verifiers; card delivery stays out of the browser. Keep it synthetic for the demo and label it. |
| G6 | Question-setter contribution | **Not implemented anywhere.** Questions arrive only as GhostForge output or `IngestIn`. Setter identity is a field in `Question`. | M2 + M1 | Scope decision needed first (team). Must never expose setter↔question or paper membership to centre views. |
| G7 | Exam discovery | No `GET /api/v1/exams` list. | M1 | Small read-only list (id, state, release_at). Coordinate with M4. |
| G8 | Lifecycle controls | All transitions exist as separate admin POSTs and return 409 on the wrong state. No "allowed next actions" field. | M1 | Add `next_actions` to `GET /exams/{exam}` derived from the same `_require` table. Coordinate with M4. |
| G9 | Connectivity & sync monitoring | Central knows registration, `connectivity_at_release`, per-centre status and releases. Local knows `online`. **Central does not record when each centre last synced or was last seen.** | M1 | Record `last_sync_at` / event counts in `sync_audit` and expose them on an admin route. |
| G10 | Local server CORS | The local server has no CORS. That is correct for the candidate surface. | M4 (config) | Use a Vite dev proxy (§5), not CORS. |
| G11 | Docker | `docker compose up` starts only the backend. Time service, chain and local server in Docker are **not verified**. | M1 | Unchanged; not claimed. |

Not in scope and not to be added: GhostShield, GhostWatch, biometrics, surveillance. GhostResponse execution also stays out: recommendations remain advisory.

## 5. Local connectivity (no backend change needed)

- Central CORS already allows `http://localhost:5173` with methods GET/POST/PUT and no credentials (cookies are not used). Override with `GHOST_CORS_ORIGINS='["http://localhost:5173"]'`. Never set `*`.
- Recommended: Vite dev proxy (M4's `vite.config.ts`) so the browser talks to one origin:
  ```ts
  server: { proxy: {
    '/api':   'http://127.0.0.1:8000',
    '/health':'http://127.0.0.1:8000',
    '/local': 'http://127.0.0.1:8200',   // centre-local server (candidate + operator views)
  } }
  ```
- Browser rules:
  - Never ship `api_tokens.json`, `operator_token`, centre credentials, trustee keys or the evidence key in the bundle or `.env` files served to the browser.
  - Tokens are pasted at runtime and kept in memory (not `localStorage`) until G1 exists.
  - Centre-facing views must not render paper ids, paper↔centre mapping, setter mapping or question content before release (`docs/THREAT_MODEL.md` §2).

## 6. Startup (native, verified commands from README)

```bash
.venv/bin/uvicorn backend.api.main:app --port 8000          # 1. central; creates data/central/{trust_anchors,api_tokens}.json
.venv/bin/python -m time_service --port 8100 --data-dir data/time_service \
    --authority-public-file data/central/trust_anchors.json  # 2. time service
(cd blockchain && npx hardhat node --port 8545)              # 3. optional chain (GHOST_BLOCKCHAIN_RPC_URL)
.venv/bin/python -m offline_client keygen --centre-id C001 --out data/centres/C001.cred \
    --public-out data/centres/C001.public.json               # 4a. per centre, before registration
.venv/bin/python -m offline_client serve --bundle data/distribution/EX-DEMO/C001.bundle.json \
    --credential data/centres/C001.cred --data-dir data/centres/C001 \
    --central-url http://127.0.0.1:8000 --port 8200          # 4b. after distribute
(cd frontend && npm run dev)                                 # 5. M4 (frontend not started per frontend/README.md)
```
Start the central API before the time service so the trust anchors exist. Admin, operator and investigator tokens are in `data/central/api_tokens.json`. The local operator token is in `data/centres/C001/operator_token`.

## 7. Demonstration workflow (HTTP; what exists today)

| # | Actor | Call | State after |
|---|---|---|---|
| 1 | admin | POST `/api/v1/exams {exam_id: EX-DEMO, release_at}` | DRAFT |
| 2 | admin | POST `/api/v1/centres` with each `C00x.public.json` | — |
| 3 | admin | POST `papers:generate {seed}` (or `papers:synthetic`, labelled) | GENERATED |
| 4 | admin | POST `allocation` | GENERATED |
| 5 | superintendent | **gap G4**: today only the simulator signs a selection. Unselected centres fall back at finalize | GENERATED |
| 6 | admin | POST `selection:finalize`, then `assignments:freeze` (and optionally `chain:anchor`) | FROZEN |
| 7 | admin | POST `distribute` (bundles and synthetic admit cards written) | DISTRIBUTED |
| 8 | trustees ×3 | **gap G3**: POST `approvals` needs a signed `TrusteeApproval`. There is no HTTP signer; today it is produced in-process (`trustee_sign`) | RELEASE_READY |
| 9 | anyone | GET `dashboard`, `readiness`, `approvals`, `chain` | — |
| 10 | centre operator | start the local server; after T: POST `/local/v1/release/online`, or central operator POST `release/{c}/offline-token` then local POST `/local/v1/release {token, channel}` | RELEASED |
| 11 | candidate | POST `/local/v1/sessions`, GET paper, PUT responses, POST submit | — |
| 12 | centre operator | POST `/local/v1/connectivity`, POST `/local/v1/sync` | — |
| 13 | investigator | POST `/evidence` (leak JSON) → POST `/incidents {dedup_key: leak:<id>}` → POST `/incidents/{id}/correlate {evidence_id}` → GET timeline, hypotheses, recommendations; admin/investigator POST `reviews` | — |
| 14 | admin | POST `close` | CLOSED |

Steps 5 and 8 cannot be done from a browser today. The rest of the workflow is complete over HTTP.

## 8. Integration test requirements (per page, before M4 marks a page done)

- **Every protected call:**
  - 401 without a token;
  - 403 with the wrong role;
  - 409 in the wrong state (lifecycle pages).
- **Centre-facing and candidate views:** a response snapshot contains no `paper_id` before release, no setter or mapping fields, and no question text before release.
- **Candidate flow:** login with a wrong PIN is rejected; the session resumes after a server restart; submit is idempotent; shuffled labels map back to the original labels (`/local/v1/responses`).
- **GhostBrain:**
  - the admin view is redacted;
  - `executed` is always `false`;
  - pre-release access without a grant gets 403.
- **Backend side:** extend `tests/forensics/test_ghostbrain_api.py`-style tests for any endpoint added for G3–G9; run the full `pytest` suite and the export check. Skipped tests are not passes.
- **E2E (M4 + M1):** run the §7 workflow against real processes, with synthetic data clearly labelled. Do not claim Docker.

## 9. Schema v1.2.0 types the UI must handle
- Regenerate TS types from `backend/schemas/json/*.v1.json` (the filenames keep `.v1`; contents are 1.2.0).
- `LeakReport.score_kind` and every `PaperAttribution` / `SetterAttribution`:
  - `score_kind: "heuristic_score" | "calibrated_posterior"`;
  - `heuristic_score: {value: 0..1, method, calibration_status: "uncalibrated"} | null`;
  - `calibrated_posterior: {probability, credible_interval: [lo, hi], credible_level, calibration_reference} | null`.
- Today GhostTrace emits **only** `heuristic_score`. Render it as "ranking score (uncalibrated)". Never show it as %, probability or likelihood, never draw an interval bar, and never imply guilt.
- `LeakItemMatch.match_type`: `exact | edited | decoy | unmatched`. An item whose value, negation or operator differs from its nearest question is published as `decoy` with `question_id: null` (D048).
- `LeakSourceClass`: `single_paper | mixed_papers | setter_memory | fabricated | inconclusive`. Show `inconclusive` as "no reliable source". It is not an error.
- GhostBrain `ranked_hypotheses[]`: `{paper_id, ranking_score, score_kind: "heuristic_score", calibration_status, supporting_evidence[], conflicting_evidence[], competing_explanations[], individual_guilt_established: false}`.

## 10. Incident workflow (HTTP, all live)
1. Investigator `POST /evidence` (the LeakSubmission JSON bytes) → `evidence_id`.
2. Investigator `POST /incidents {dedup_key: "leak:<leak_id>", summary}` → `incident_id` (idempotent).
3. Pre-release only: admin `POST /forensics/early-access {incident_id, reason, minutes}` → `grant_id`. The investigator sends it as `X-Forensic-Grant`; it works only for that incident, that exam, and before it expires.
4. Investigator `POST /incidents/{id}/correlate {evidence_id}` returns:
   - the report (v1.2.0);
   - risk assessment, correlation, ranked hypotheses;
   - recommendations (advisory);
   - `bundle_evidence_id`;
   - `executed: false`.
5. Investigator `GET …/timeline | /assessments | /hypotheses`; investigator or admin `GET …/recommendations`.
6. Investigator or admin `POST …/reviews {decision: accepted|rejected|needs_more_evidence, idempotency_key, comment?}`. Repeating it returns `created: false`.

A review records a human decision. It never executes anything, and the UI must not present it as an action taken.

**Error codes** (`{detail, code}`; protected errors also send `Cache-Control: no-store`):

| Status | Code | Meaning |
|---|---|---|
| 401 | — | no token |
| 403 | — | wrong role |
| 403 | `pre_release_restricted` | pre-release access without a valid grant for this incident |
| 403 | `evidence_forbidden` | caller may not read this evidence |
| 403 | `event_source_not_authorized` | caller may not submit this event category |
| 404 | `evidence_not_found` | unknown evidence or incident, or one belonging to another exam (incidents use the same code) |
| 409 | `incident_leak_mismatch` | evidence is for a different leak than the incident |
| 409 | `event_conflict` | event id reused with different content |
| 409 | lifecycle code | wrong exam state |
| 413 | `evidence_too_large` | upload over the size limit |
| 422 | `evidence_invalid` / `invalid_request` / `event_rejected` | malformed input |
| 429 | `event_rejected` | backpressure or flood |
| 501 | `ghostbrain_not_integrated` | M3 absent |
| 503 | `ghostbrain_unavailable` | production dependency failed (never a synthetic fallback) |

## 11. Data visibility (enforced server-side; the UI must not try to work around it)

| Data | Visible to |
|---|---|
| Question content, paper membership, paper↔centre mapping | investigator only: after release, or before release with an incident-scoped grant |
| Original evidence bytes, decrypted evidence bundle | investigator, with a stated purpose |
| Hypotheses, assessments, full incident entries, timeline | investigator only |
| Incident metadata, entry counts, recommendations, human reviews | also admin (`redacted: true` view) |
| Setter attributions | central/investigator only. `redact_for_centre` strips them; never show them on centre-facing pages |
| Centre and candidate pages (local server) | `/local/v1/*` only; nothing from forensic routes |

## 12. Production factory signatures (for M4/M3 reference; the browser never calls these)
```python
backend.forensics.integration.build_forensic_context(system, *, max_upload_bytes=10485760) -> ForensicContext
backend.forensics.integration.load_investigator()            # -> make_investigator() or None
backend.forensics.integration.load_ghostbrain(context, *, db_path=None)
backend.forensics.ghostbrain_api.load_production_ghostbrain(context) -> (service | None, status)
backend.leak_intelligence.investigator.make_investigator() -> GhostTraceInvestigator
GhostTraceInvestigator.investigate_forensic_details(leak, inputs: ForensicInputs) -> (LeakReport, ForensicEvidenceBundle)
backend.leak_intelligence.brain.orchestrator.make_ghostbrain(*, context=None, db_path=None, data_provider=None,
    evidence_dir=None, synthetic_mode=False, evidence_store=None, audit_adapter=None)
    # with context=ForensicContext -> ProductionGhostBrainService; synthetic_mode/db_path with a context are refused
ProductionGhostBrainService(context, *, data_provider=None, evidence_store=None, audit_adapter=None)
ProductionGhostBrainService.analyze_leak(submission, *, source_evidence_id, caller: CallerContext, actor: Actor,
    grant_id=None) -> ProductionAnalysisResult
ProductionGhostBrainService.record_human_review(exam_id, incident_id, *, decision, idempotency_key, reviewer: Actor,
    comment="") -> (sequence, created)
backend.leak_intelligence.response.make_ghostresponse(brain, *, approval_verifier=None, execution_adapter=None,
    fairness_verifier=None, assignment_state_verifier=None, executor_config=None)   # NOT wired to HTTP; advisory
backend.paper_engine.make_paper_generator() / make_fairness_verifier()
```
Dependencies of the production GhostBrain:
- M1's `ForensicContext`: database, EvidenceVault (with its key), IncidentStore, release gate, audit snapshots;
- GhostTrace (`make_investigator`);
- `backend.forensics.response_auth.authenticated_caller` for the CallerContext.

If any of them is missing, the API fails closed (501/503).

