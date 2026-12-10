# API and data contracts — v1.2.0

Owner: Member 1. Source of truth: `backend/schemas/models.py` (Pydantic) →
generated `backend/schemas/json/<Name>.v1.json` (JSON Schema) and `tests/fixtures/*.json`.

## Versioning
- Every object carries `schema_version: "1.2.0"` (v1.2.0, D046: uncertainty contract, see docs/SCHEMA_V1_2_MIGRATION.md; earlier:  (D014: additive AuditEvent fields, AssignmentLeaf/Proof); unknown fields are rejected (`extra=forbid`).
- Patch: docs only. Minor: new optional field. Major: anything else → new `vN` schema files.
- After any change: `python -m backend.schemas.export`; `pytest` fails if generated files are stale.
- Hash/sign only via `backend/schemas/canonical.py` (sorted keys, no whitespace, UTF-8).
- Timestamps: UTC ISO-8601 strings ending in `Z`. IDs: `EX-…`, `T01–T10`, `S01–S40`,
  `Q0001–Q3000`, `P0001–P1500`, `C001–C500`, trustees `1–5`.

## Shared models
| Model | Class | Key invariants enforced in-model |
|---|---|---|
| `QuestionContent` | DISTRIBUTABLE | 4 options A–D; no answer/difficulty/setter |
| `ProtectedQuestionMetadata` | CENTRAL-ONLY | setter, correct option, Rasch difficulty, content hash |
| `Question` | CENTRAL-ONLY | content + protected, ids match |
| `Paper` | CENTRAL-ONLY | 90 unique ids; 10 topics × 9; setter counts sum 90, each ≤6 |
| `DistributedPaper` | DISTRIBUTABLE | 90 unique `QuestionContent`, 9 per topic, 1 mark |
| `FairnessReport` | CENTRAL-ONLY | spread = max−min; `passed` ⇒ all spreads ≤0.5 at all θ levels |
| `Centre` | PUBLIC | public keys + credential commitment only |
| `CentreAssignment` | CENTRAL-ONLY (leaf public) | 3 distinct candidates; selected ∈ candidates; frozen ⇒ timestamp + leaf |
| `AssignmentCommitment` | PUBLIC | signed Merkle root |
| `ReleaseContext` | PUBLIC | binding context (AAD/HKDF info) |
| `EncryptedPackage` | DISTRIBUTABLE | AES-256-GCM, HKDF-SHA256, commitments for trustees 1–5, time commitment, signature |
| `TrusteeApproval` | PUBLIC | trustee 1–5, signed statement |
| `ReleaseToken` | sent at T | 3 distinct trustee shares; 99 B raw / 132 B Base64 |
| `AuditEvent` | PUBLIC | hash-chained |
| `LeakSubmission` | CENTRAL-ONLY | 20–90 items |
| `LeakReport` | CENTRAL-ONLY | one match per item; ≤3 papers; `score_kind` explicit and equal on every attribution; `heuristic_score` has no probability/interval; `calibrated_posterior` needs probability ∈ interval, level and calibration reference (D046) |
| `ComplianceResult` | PUBLIC | overall status derived from checks (fail > pending > pass) |

Structural validation ≠ requirement satisfaction: e.g. `Paper` checks its *claimed* counts; the
`FairnessVerifier` must recompute them from the bank.

## Module interfaces (`backend/core/interfaces.py`)
| Interface | Owner | Methods |
|---|---|---|
| `PaperGenerator` | M2 | `generate(bank, num_papers, seed) -> list[Paper]`, `render(paper, bank) -> DistributedPaper` |
| `FairnessVerifier` | M2 | `verify(papers, bank, report_id) -> FairnessReport` |
| `CentreSelector` | M1 | `commit_and_select(exam_id, centres, papers, seed_commitment) -> list[CentreAssignment]` |
| `PackageEncryptor` | M1 | `encrypt(paper, context, centre)`, `decrypt(package, token, centre_credential)` |
| `TrusteeApprovalService` | M1 | `submit`, `approvals`, `quorum_reached` |
| `TimeReleaseService` | M1 | `commitment(exam_id, release_at)`, `reveal(exam_id, release_at)` |
| `OnlineReleaseService` | M1 | `release(exam_id, centre_id) -> ReleaseToken` |
| `OfflineReleaseService` | M1 | `issue_token(exam_id, centre_id) -> str` (Base64 ≤200 B) |
| `AssignmentIntegrityService` | M1 | `freeze`, `prove`, `verify` |
| `AuditLog` | M1 | `append`, `verify_chain` |
| `ForensicInvestigator` | M3 | `investigate(leak, bank, papers, assignments) -> LeakReport` |
| `DashboardService` | M1 (for M4) | `summary(exam_id) -> dict` |
| `ComplianceService` | M1 | `run(exam_id) -> ComplianceResult` |

## HTTP endpoints

### Authentication
| Kind | How | Used by |
|---|---|---|
| public | none | read-only views with no central-only data |
| session (live) | `Authorization: Bearer gps_…` from `POST /api/v1/auth/login`; capabilities map roles: exam_authority→admin+operator, security_ops→investigator, plus trustee / centre_admin / paper_setter principals | every staff action in a live deployment |
| `admin` / `operator` / `investigator` (static) | `Authorization: Bearer <token>` from `data/central/api_tokens.json` (generated, 0600). **Disabled** when `GHOST_STATIC_ROLE_TOKENS=false` (live deployment) | tests, simulation, scripts |
| centre | `X-Centre-Id`, `X-Centre-Nonce`, `X-Centre-Issued-At`, `X-Centre-Signature` = Ed25519 over canonical `{action, exam, centre, nonce, issued_at}` (single-use nonce, ±300 s) | centre actions; helper `offline_client.server.signed_centre_headers` |
| self-signed | the body carries the actor's signature | trustee approvals, superintendent selection |

Errors: `{detail, code}`. Status codes: 401 unauthenticated, 403 forbidden/invalid signature/replay,
404 unknown, 409 lifecycle conflict (e.g. `before_release_time`), 422 invalid input,
503 time service unavailable.

### Endpoints (implemented, `backend/api/main.py`; tests in `tests/integration/test_api_flow.py`)
| Method | Path | Auth |
|---|---|---|
| GET | `/health` | public |
| GET | `/api/v1/schemas`, `/api/v1/schemas/{name}` | public |
| GET | `/api/v1/trust-anchors` | public (authority/coordinator/time/trustee public keys) |
| GET | `/api/v1/centres` | public (public records only) |
| POST | `/api/v1/centres` | admin |
| POST | `/api/v1/exams` | admin |
| GET | `/api/v1/exams/{exam}` | public |
| POST | `/api/v1/exams/{exam}/papers:ingest` | admin. Body `{bank, papers, fairness_report, candidate_groups?}` (M2 output; passes M1 gate; groups per D036/D040: `[[p,p,p],…]` or GhostForge `[{group_id, paper_ids}]`) |
| POST | `/api/v1/exams/{exam}/papers:generate` | admin. Body `{seed?: int=2026}`. Runs M2 GhostForge (`build_bank`, `make_paper_generator().generate(bank, 1500, seed)`, `make_fairness_verifier().verify`, `last_groups`) server-side and ingests through the same gate. ~100 s, synchronous. 501 `ghostforge_not_integrated` if `backend.paper_engine` is missing; never falls back to fixtures. Returns the ingest stats + `source`, `candidate_groups_supplied`, `performance` |
| GET | `/api/v1/exams/{exam}/analytics/papers` | public like `/dashboard`; **aggregates only** (no question text, answers, paper membership or setter→question mapping). Fields: `data_source`, `generator_versions`, `papers_ingested`, `questions{total, topics{T01..}}`, `setters{total, per_setter{S01..: count}}`, `candidate_papers`, `selected_papers`, `rasch_spreads{candidates, selected}{"-1.0","0.0","1.0": {min,max,spread}}`, `exposure{candidates, selected}{question{min,max,mean,unused}, setter{min,max,mean,max_in_any_paper}}`, `centre_overlap{mode, pairs, max_overlap, mean_overlap, zero_overlap_pairs}` (actual allocations; null before allocation), `generation_performance` (from the generation audit event; null for file ingest), `fairness_report{report_id, passed, all_constraints_satisfied, max_pairwise_overlap, mean_pairwise_overlap, max_question_reuse}`, `compliance_R03_R09{R0x: {status, measured}}`. Every value is computed from stored data (D041/D045) |
| POST | `/api/v1/exams/{exam}/papers:synthetic` | admin (labelled SYNTHETIC-FIXTURE) |
| POST | `/api/v1/exams/{exam}/allocation` | admin |
| GET / POST | `/api/v1/exams/{exam}/selection/{centre}` | centre-signed view / signed label |
| POST | `/api/v1/exams/{exam}/selection:finalize` | admin |
| POST | `/api/v1/exams/{exam}/assignments:freeze` | admin → `AssignmentCommitment` |
| GET | `/api/v1/exams/{exam}/assignments/commitment` | public |
| GET | `/api/v1/exams/{exam}/assignments/{centre}/proof` | centre → `AssignmentProof` |
| POST | `/api/v1/exams/{exam}/assignments:verify-proof` | public |
| GET | `/api/v1/exams/{exam}/assignments:verify` | admin, investigator |
| POST | `/api/v1/exams/{exam}/distribute` | admin |
| GET | `/api/v1/exams/{exam}/packages/{centre}` | centre → signed bundle |
| GET | `/api/v1/exams/{exam}/approvals/statement` | public |
| GET / POST | `/api/v1/exams/{exam}/approvals` | public / trustee-signed `TrusteeApproval` |
| GET | `/api/v1/exams/{exam}/readiness` | public |
| POST | `/api/v1/exams/{exam}/release/{centre}` | centre → `{token, raw_bytes}` (409 before T) |
| POST | `/api/v1/exams/{exam}/release/{centre}/offline-token[?qr=true]` | admin, operator → `{token_b64, raw_bytes, encoded_bytes[, qr_svg]}` |
| GET / POST | `/api/v1/exams/{exam}/chain`, `/chain:anchor` | public / admin |
| POST | `/api/v1/exams/{exam}/audit:checkpoint` | admin |
| POST | `/api/v1/exams/{exam}/audit/sync` | centre → `SyncResult` |
| GET | `/api/v1/exams/{exam}/audit`, `/releases` | investigator |
| GET | `/api/v1/exams/{exam}/forensics/{papers,bank,assignments}` | investigator (central-only data) |
| GET | `/api/v1/exams/{exam}/dashboard`, `/compliance` | public (`data_source` flags synthetic) |
| POST | `/api/v1/exams/{exam}/close` | admin |

Local exam server (`offline_client/server.py`, per centre): `/local/v1/status`, `/release`,
`/release/online`, `/sessions`, `/sessions/{sid}/paper`, `/sessions/{sid}/responses` (PUT),
`/sessions/{sid}/submit`, `/responses`, `/connectivity`, `/audit`, `/sync`.

### Forensic endpoints (M1 for M3; see docs/FORENSIC_INTEGRATION.md §7)
`forensics/release-evidence`, `forensics/audit-snapshot`, `forensics/checkpoints` (admin, investigator);
`forensics/early-access` (admin); `evidence` upload/list/metadata/content/verify/custody (investigator, admin;
content investigator-only). `forensics/{bank,papers,assignments}` now return **403 `pre_release_restricted`**
before RELEASED unless an `X-Forensic-Grant` is supplied. `forensics/papers` adds `token_issued` and
`decryption_confirmation`. The dashboard adds `release_evidence` counts; `releases` is unchanged and counts token issuance.
Forensic response models are versioned `forensic-1.0.0` (M1-owned); shared contracts are **v1.2.0**.

### Live deployment endpoints (D050; `backend/api/workspace_routes.py`, tests in `tests/integration/test_workspaces_api.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/api/v1/auth/login` | public | `{identifier, password, selected_role_hint, centre_id_hint?}` → session + principal. 401 `invalid_credentials`, 403 `role_mismatch`, 423 `account_locked` (5 failures / 15 min) |
| GET | `/api/v1/auth/session` · POST `/auth/refresh` · `/auth/logout` · `/auth/reauthenticate` | session | 8 h absolute, 30 min idle; refresh rotates; logout revokes (later calls 401 `session_expired`) |
| POST | `/api/v1/auth/otp/challenge`, `/otp/verify` | — | **501 `otp_not_enabled`** (not implemented) |
| GET | `/api/v1/exams` | public | exam list (id, state, release_at) |
| GET/POST/PUT | `/api/v1/exams/{exam}/setter/portfolio`, `/setter/questions[/{qid}]`, `/setter/questions/{qid}:submit`, `/setter/review`, `POST /setter:finalize {confirm:true}` | paper_setter (own questions only; own topic) | quota 75; min submissions `GHOST_SETTER_MIN_SUBMISSIONS` |
| GET/POST | `/api/v1/exams/{exam}/centres/{c}/candidates` | centre_admin (own centre, else 403 `cross_centre_forbidden`) or exam_authority | POST returns the admit-card PIN **once**; scrypt hash signed into the bundle roster |
| POST | `/api/v1/trustees/{n}/key` `{public_key_b64}` | admin | enrol a trustee device key (immutable; 409 `trustee_key_exists` / `trustee_key_reused`) |
| GET | `/api/v1/trustees` | public | key mode + per-trustee key source/id |
| GET | `/api/v1/exams/{exam}/approvals/status` | public | statement, per-trustee decision + signature `verified/absent/invalid:*` (re-verified server-side), quorum, time-lock (display; enforced by the time service) |
| POST | `/api/v1/exams/{exam}/papers:generate` `{seed, scale: full\|registered_centres}` | admin | M2 GhostForge; returns `scale`, `question_sources` (setter-contributed vs template) |
| POST | `/api/v1/exams/{exam}/leaks` | investigator | M3 GhostTrace (integrated) |
| GET | `/runtime-config.json` (central and centre hosts, when serving the frontend) | public | `{data_mode:"live", central_api_url, local_api_url, host_role, centre_id}` |

Centre server (`offline_client/server.py`) additions: `GET/POST /local/v1/selection` (operator; signs the blind
choice with the centre key), `POST /local/v1/bundle:fetch` (centre-signed GET of its package) and
`/local/v1/bundle:import`, `status.stage` = `awaiting_bundle|staged|released`. `GET /local/v1/sessions/{sid}/paper`
now returns `selected_display_label` per question, `duration_minutes`, `deadline_at`, `server_time` and
`submitted_at`. `PUT …/responses` answers 409 after the deadline (+30 s grace).

### GhostBrain (M3 `ProductionGhostBrainService`, M1 routes; D047) — for M4
All routes need `Authorization: Bearer <role token>`. Identity, role and provenance come ONLY from the token; bodies are strict (unknown fields → 422). No route executes any operational action (`executed: false`); recommendations are advisory.

| Method | Path (`/api/v1/exams/{exam}` +) | Roles | Request | Response |
|---|---|---|---|---|
| POST | `/incidents` | investigator | `{dedup_key: "leak:<leak_id>" \| short id, summary}` | `{incident_id, exam_id, created}`; idempotent per dedup_key |
| GET | `/incidents` | investigator, admin | — | `{exam_id, incidents: [{incident_id, kind, summary, created_by, created_at}]}` |
| GET | `/incidents/{id}` | investigator (full), admin (**redacted**) | — | investigator: incident + all `entries`. admin: metadata, `redacted: true`, `entry_counts`, entries of type `recommendation`/`human_review` only |
| POST | `/incidents/{id}/correlate` | investigator | `{evidence_id}`; header `X-Forensic-Grant` before release | `{incident_id, status, source_evidence_id, report (LeakReport), bundle_evidence_id, risk_assessment, correlation, ranked_hypotheses, recommendations, audit_verification, executed:false, interpretation}` |
| POST | `/security-events` | investigator | `{event_id, category, source_event_id, observed_at, incident_id?, actor_ref?, centre_id?, paper_id?, session_id?, device_ref?, payload?}` | `{status, incident_id, event_id, provenance, persisted, executed:false}` |
| GET | `/incidents/{id}/timeline` | investigator | — | `{incident_id, timeline: [entry]}` |
| GET | `/incidents/{id}/assessments` | investigator | — | `{incident_id, assessments: [...]}` |
| GET | `/incidents/{id}/hypotheses` | investigator | — | `{incident_id, score_note, ranked_hypotheses: [...]}` (heuristic scores, not probabilities) |
| GET | `/incidents/{id}/recommendations` | investigator, admin | — | `{incident_id, executed:false, recommendations: [...]}` |
| POST | `/incidents/{id}/reviews` | investigator, admin | `{decision: accepted\|rejected\|needs_more_evidence, idempotency_key, comment?}` | `{incident_id, sequence, created, executed:false}`; same key → `created:false` |

Analysis workflow:
1. `POST /evidence` (investigator) with the LeakSubmission JSON bytes → `evidence_id`.
2. `POST /incidents {dedup_key:"leak:<leak_id>"}`.
3. Before release only: admin `POST /forensics/early-access {incident_id, reason, minutes}`. The grant works only for that incident.
4. `POST /incidents/{id}/correlate {evidence_id}`.

The submission analysed is parsed from the **stored bytes** (hash re-checked), so the request cannot substitute content.
Errors (`{detail, code}`):
- 401 / 403 role
- 403 `pre_release_restricted`
- 404 unknown or other-exam incident/evidence
- 409 `incident_leak_mismatch`
- 422 `evidence_invalid` / `invalid_request` / `event_rejected`
- 403 `event_source_not_authorized`
- 501 `ghostbrain_not_integrated` (M3 absent)
- 503 `ghostbrain_unavailable` (production dependency failed; never a synthetic fallback)

The new routes `assessments`, `hypotheses` and `security-events` need M4's agreement before frontend use.

### Schema v1.2.0 in forensic responses (D046/D048)
- `POST /leaks` → `report` and `POST /incidents/{id}/correlate` → `report` are `LeakReport` v1.2.0 with `score_kind: "heuristic_score"`. Every attribution carries `heuristic_score {value, method, calibration_status: "uncalibrated"}`; there is no posterior and no credible interval.
- `ranked_hypotheses[].score_kind` is `"heuristic_score"`.
- Items whose value, negation or operator differs from the nearest bank question are published as `match_type: "decoy"` with `question_id: null`.
- `audit_verification` in GhostBrain responses is a bounded projection: per-event results become counts by status plus a sample of non-verified entries, and `snapshot_sha256` is kept for verification.
- Frontend contract, workflow, error codes and visibility rules: docs/FRONTEND_INTEGRATION.md.

