# Final repository audit (in progress)

Branch: `main` (single source of truth since D052). Recovery points: tag `baseline/final-fullstack-57ebff3`,
branches `m1/final-fullstack` and `m1/product-final`, plus all `m2/*`, `m3/*`, `m4/*` branches.

**Honesty statement.** This audit is NOT a complete line-by-line review. 448 tracked files (~54k authored lines).
Only the units in §2 were reviewed, and that review was security-focused. §4 lists everything not yet reviewed.

## 1. Method

* Authorization was inventoried by **runtime introspection** of FastAPI's `app.routes` dependency trees, not by
  reading code: the guard of every route and the role set inside each `role()` closure. Results are in §3.
* Each defect below was reproduced or demonstrated by a failing regression test before it was patched.
* Feature trace (frontend → adapter → authN → authZ → backend → DB → crypto → audit → response) has been done for:
  * trustee approval;
  * staff dashboards;
  * superintendent operations;
  * candidate examination.
  The other traces are pending (§4).

## 2. Reviewed units and findings

| ID | Path | Defect | Security impact | Patch | Regression test | Residual limitation |
|---|---|---|---|---|---|---|
| D-01 | `backend/api/main.py` `role()` | Exam-bound sessions were not checked against `{exam_id}` in the path on role-guarded routes. Only routes that called `bound_exam` explicitly were protected. | An investigator or superintendent bound to exam A could read audit, evidence and incidents of exam B (cross-exam IDOR) | `role()` now compares the principal's `exam_id` with the path's `exam_id` (403) | `test_exam_isolation_dashboard_gate_and_refresh_lifetime` | Routes keyed by other ids (e.g. `/evidence/{id}` without an exam in the path) rely on their own handlers; not all re-traced yet |
| D-02 | `backend/core/accounts.py` `refresh` | Refresh created a session with a NEW 8 h absolute expiry | A stolen token could be kept alive indefinitely by refreshing | The rotated token inherits the original `expires_at` | same test (two refreshes keep `expires_at`) | none known |
| D-03 | `backend/api/main.py` `POST /approvals` | No authentication. Any holder of a validly signed approval file could submit it. | Weak today, because the signature is still verified against the trustee's enrolled key. But §8.2 requires identity binding (T1 cannot approve as T2). | With static role tokens disabled (live deployments), a trustee session whose `trustee_number` equals `approval.trustee_id` is required | `test_external_trustee_keys_quorum_and_time_locked_release` (401 without session; T5 cannot submit T1/T2/T4 approvals) | In development mode (static tokens enabled) approvals remain signature-only, which the existing simulation relies on |
| D-04 | `GET /readiness`, `/dashboard`, `/compliance`, `/analytics/papers` | Public | Disclosed exam progress and setter-exposure aggregates to anyone on the LAN | In live mode, require any staff session bound to that exam (`staff_read`) | same test (401 / 403 / pass) | Still public in development mode. `/exams`, `/approvals/status`, `/chain`, `/assignments/commitment` and `/approvals/statement` stay public by design: they are verification material for trustees and centres |
| D-05 | `offline_client/server.py` operator auth | Superintendent had to paste a long static token into the browser | Token in clipboard and browser memory. No per-person accountability, no lockout, no expiry. | Centre-local accounts (`operator-add`): scrypt, HttpOnly SameSite=Strict cookie, 8 h / 30 min, lockout 5→15 min, `X-GP-Request` CSRF header. Works with central offline. Static token kept for CLI. | `tests/release/test_local_auth.py` (session, CSRF, logout, lockout) | Accounts are per centre laptop; no central revocation while the centre is offline (by design) |
| D-06 | `offline_client/server.py` candidate routes | The session id in the URL was the only authorization | Anyone who saw or guessed a session id could read the paper, answer or submit for that candidate | Per-login secret (HttpOnly cookie or `X-Candidate-Secret`). The hash is stored. A new login invalidates the old terminal. PIN lockout with superintendent unlock. | `test_candidate_session_id_alone_is_not_authorisation`, `test_candidate_pin_lockout_and_superintendent_unlock` | PINs are 6 digits. Lockout limits online guessing; offline guessing against a stolen roster is limited only by scrypt (n=2^12) |
| D-07 | `offline_client/server.py` timing | Deadline = later of (release, session start) + duration, i.e. per login. Re-release overwrote `released_at`. Wall clock used directly. | Re-release or a late login extended time. Rolling back the system clock reopened answers. | Immutable `exam_window` fixed at first release. `release_state` is insert-once. Clock high-water mark (`LocalClock`). Finalisation at the deadline. | `test_window_immutable_stale_replay_deadline_and_signed_manifest` | Late-arriving candidates get the remaining common window (policy choice, documented). The high-water mark cannot detect a clock set FORWARD. |
| D-08 | `offline_client/server.py` answers | Retried saves were applied in arrival order | An older retry arriving after a newer save overwrote the candidate's latest answer | Optional monotonic `seq`; stale updates get 409 `stale_update` (the frontend drops them) | same test | Clients that omit `seq` keep last-write-wins |
| D-09 | `offline_client/server.py` restart | The paper existed only in memory and was lost on restart. The superintendent had to re-release, which also reset the clock (see D-07). | Availability; timer manipulation | Release token persisted (0600) after T; paper re-decrypted at startup; window unchanged | `test_restart_recovers_sessions_and_paper_without_plaintext_on_disk` (asserts no plaintext stem on disk) | After T, disk access plus the centre credential reveals the paper (documented in DEPLOYMENT §6) |
| D-10 | `offline_client/server.py` submit | Submit recorded only a timestamp; no receipt | Nothing bound to the final record could be shown to the candidate or verified centrally | Atomic finalisation writes one centre-signed manifest (`ghostscore-manifest/v1`, no answer key). Receipt shows the submission id and manifest SHA-256. Duplicate submit returns the same receipt. | same test (signature verified with the centre key) | Manifest sync to central and scoring are GhostScore work (pending, §5) |
| D-11 | `backend/core/provision.py` | Authority account was exam-bound | After D-01, the Central Authority could not create or manage a second exam | National authority is provisioned unbound; other roles stay exam-bound | covered by integration tests | none |

## 3. Route authorization inventory (central API, by introspection)

* **Public:**
  * health, schemas and trust anchors;
  * `GET /centres`, `GET /exams`, `GET /exams/{id}`;
  * commitment, Merkle proof verification and chain status;
  * approval statement, approval list and approval status;
  * `GET /trustees`;
  * auth endpoints;
  * `POST /selection/{centre}` (verified by the centre signature).

  Readiness, dashboard, compliance and analytics are public in development mode only; in live mode they need a staff session (D-04).
* **Trustee session (live):** `POST /approvals` (D-03).
* **admin:**
  * generate, create exam and centres;
  * ingest and synthetic;
  * allocation, finalize, freeze, distribute;
  * anchor, checkpoint, close;
  * trustee key enrolment.
* **admin or operator:** offline-token issuance.
* **admin or investigator:**
  * audit and releases;
  * verify;
  * evidence list, meta, verify and custody;
  * incident list and get, recommendations, reviews;
  * forensic release-evidence, snapshot and checkpoints.
* **investigator:**
  * forensic papers, bank and assignments (state- or grant-gated, D035);
  * evidence upload and content;
  * leaks;
  * incident create and correlate;
  * security events, timeline, assessments, hypotheses.
* **paper_setter:** setter routes (`bound_exam` and own `setter_id`).
* **centre_admin or exam_authority:** roster.
* **Centre signature (Ed25519 + single-use nonce, D027):**
  * selection view;
  * packages;
  * proof;
  * release;
  * audit sync.
* Capability mapping: `exam_authority` → admin + operator; `security_ops` → investigator.

Centre server (`/local/v1`):
* **Public:** status, plus candidate login (PIN, with lockout).
* **Candidate secret:** paper, responses, submit and receipt.
* **Superintendent session or static operator token:** everything else.

## 4. Not yet reviewed (explicit inventory)

These units have NOT received a line-by-line review in this audit. Their existing tests pass, but that is not
a review.

* `backend/paper_engine/**` (M2, GhostForge): only gate re-validation (D023) and generation wiring (D045) traced.
* `backend/leak_intelligence/**` (M3): only the factory and API boundaries (D042, D047) traced. GhostTrace and
  GhostBrain internals not reviewed.
* `backend/forensics/**` apart from route guards: evidence vault crypto (D033) and the PDF worker sandbox (D032 and
  D043) have NOT been re-reviewed in this pass.
* `backend/security/package.py`, `threshold`/share custody, `time_service/**`, `blockchain/**`: not re-reviewed.
  Share custody is the known limitation from D050; §8.3 work is pending.
* `backend/core/system.py` state machine: lifecycle transitions not re-traced.
* `frontend/src/**` outside `features/live`, `services/live` and the shell: mock-mode pages not reviewed (they are
  unreachable in live mode, as enforced by `factory.ts`).
* `deploy/**`, `scripts/**` other than `live_rehearsal.py`.
* Dependencies: no fresh `pip-audit` / `npm audit` run in this pass.

## 5. Remaining product work (continuation point)

The phases from the master prompt are not complete. Next, in order:

1. GhostReview: superintendent reviewer capability, immutable revisions, blind answer verification, checklist,
   bank snapshot and commitment. Then GhostForge approved-bank mode.
2. Browser trustee signing (WebCrypto Ed25519 with capability detection), the full rejection-test list, and share
   custody (§8.3).
3. Distribution status distinctions, configurable T before commitment, bundled offline QR decoder.
4. GhostScore GS1–GS9: central manifest sync and verification, answer-key snapshots, scoring, publication.
5. Investigator consolidation into two workspaces; GhostResponse out of navigation; frontend control inventory.
6. Deployment for Mac, PC1, PC2, PC3 and mobile devices; persistent chain or fresh-exam rule.
7. GhostVault (last); physical checklist (PENDING_PHYSICAL_VERIFICATION).
