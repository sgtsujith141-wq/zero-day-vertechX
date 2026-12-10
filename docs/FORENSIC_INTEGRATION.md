# Forensic integration — M1 infrastructure for M3 (GhostTrace / GhostBrain)

Owner: Member 1. Status as of 2026-12-10, branch `m1/forensic-integration`.
M3's code is **not** in this repository yet. Nothing below implements GhostTrace or GhostBrain.
The `/leaks` and GhostBrain routes return `501` until M3's factories are merged.

| Area | Status |
|---|---|
| pypdf dependency + sandboxed PDF intake | implemented, tested |
| Release evidence (issuance vs. confirmed decryption) | implemented, tested |
| Verified audit snapshots, checkpoint and blockchain statuses | implemented, tested |
| GhostEvidence encrypted vault + chain of custody | implemented, tested |
| Incident persistence (append-only, idempotent) | implemented (Python), HTTP routes **pending** |
| Pre-release access restriction + scoped early-access grants | implemented, tested |
| `POST /leaks` → `make_investigator()` | adapter implemented; **501 until M3 merges** |
| GhostBrain (`make_ghostbrain()`) | loader only; signatures **not assumed**; routes **501** |
| R19–R24 review | **deferred** until M3's branch and tests are available |

## 1. Approved PDF dependency
- `pypdf==7.3.1` (in `backend/requirements.txt`; D032). This is the newest release. On 2026-12-10, neither OSV nor
  PyPI listed any advisory against it; all 119 published pypdf advisories are fixed in ≤ 6.21.4. Requires Python 3.10 or later.
- **Ownership:** M3 owns turning extracted text into questions and interpreting it forensically. M1 owns
  upload authorization, size and resource limits, isolation and evidence handling.
- **Never call `pypdf` directly on untrusted bytes in the API process.** Use:

```python
from backend.forensics.pdf_intake import PdfLimits, PdfExtraction, extract_pdf_text

res: PdfExtraction = extract_pdf_text(data: bytes, limits: PdfLimits = PdfLimits())
# res.status: "ok" | "ocr_required" | "rejected"
# res.reason: None | "no_usable_text_layer" | "too_large" | "not_a_pdf" | "encrypted_pdf_unsupported" |
#             "too_many_pages" | "no_pages" | "malformed_pdf" | "timeout" | "resource_limit" | "parser_failure"
# res.text (only when ok, bounded), res.text_truncated, res.pages, res.flags, res.input_sha256, res.text_sha256
```
Defaults: 10 MiB, 100 pages, 2,000,000 characters, 20 s timeout, 768 MB address space, configurable via
`GHOST_EVIDENCE_MAX_UPLOAD_BYTES`, `GHOST_PDF_MAX_PAGES`, `GHOST_PDF_MAX_TEXT_CHARS`,
`GHOST_PDF_PARSE_TIMEOUT_S` and `GHOST_PDF_PARSE_MEMORY_MB`.

Isolation:
- The parser runs in a `python -I` subprocess with an empty environment and a temporary working directory.
- rlimits: CPU, address space (Linux only; macOS ignores it, so the CPU limit and parent timeout apply there), file size 0, no core dumps.
- An audit hook blocks sockets, process creation and writes.
- JavaScript, actions and attachments are **reported** (`flags`), never executed or opened. No URLs are fetched.
- Encrypted PDFs are rejected.
- File type comes from the content's magic bytes, never from names or MIME headers.
- A PDF with no usable text layer returns `ocr_required` with empty text. Nothing is fabricated.
- The original bytes are always kept in the vault, even when parsing fails.

## 2. Release evidence (`backend/forensics/reader.py`, D031)

```python
from backend.forensics.reader import ForensicReader
from backend.forensics.models import ReleaseEvidenceReport, ReleaseEvidence, ReleaseStage, ConfirmationStatus

reader = ForensicReader.from_system(system)          # opens its OWN sqlite connection with mode=ro
rep: ReleaseEvidenceReport = reader.release_evidence("EX-...", check_anchors=False)
```
`stage` takes one of these values:
- `assigned`
- `distributed`
- `decryption_unconfirmed` (token issued, no verified decryption event)
- `decryption_confirmed`
- `candidate_session_started`

`confirmation_status` is `confirmed` | `unconfirmed` | `rejected`.

**Issuing a token never confirms decryption.** A record is `confirmed` only when a `PACKAGE_DECRYPTED`
event passes every check below.
- **Issuer:** it comes from the centre's own chain (`actor_type == "centre"`, `actor_id == centre_id == event.centre_id`), for the right exam.
- **Signature:** hash and Ed25519 signature verify against the centre's **registered** key.
- **Chain:** the centre's complete chain verifies, with no mismatch against a retained checkpoint.
- **Paper:** `paper_id` equals the frozen assignment's selected paper.
- **Full context** (`decrypt-evidence/v1` events, emitted by `offline_client/server.py` from this branch on):
  - `package_id`, `package_sha256`, `merkle_root` and `release_at` equal the frozen package context;
  - `token_raw_sha256` equals the centrally issued token hash for that channel.
  - Older events carry only `channel`, `paper_id` and `questions`. They can still confirm, with
    `context_binding = "paper_only"`. Missing fields are never invented.

What else to know:
- **Offline centres** stay `unconfirmed`, with chain `sync_status = synchronization_pending`, until their
  signed events are synchronised.
- **Anomalies** are reported, not hidden. Examples: a decryption confirmed with no token issued centrally, or a
  centre-reported time before T (local clocks are untrusted).
- **Limitation:** a confirmation is the centre's signed **attestation**. It is not hardware-backed proof; a compromised
  centre key could sign false reports.

Example record (real output from the test harness, synthetic data):
```json
{"exam_id": "EX-TEST2027", "centre_id": "C006", "paper_id": "P0011", "package_id": "PKG-C006-668b5ed6",
 "package_sha256": "e643…", "assignment_leaf_sha256": "37d1…", "assignment_root_sha256": "4598…",
 "stage": "decryption_confirmed", "assigned": true, "distributed": true, "token_issued": true,
 "release_channels": ["offline"], "authorized_release_at": "2027-03-01T09:00:00Z",
 "token_issued_at": "2026-12-10T08:43:52.765657Z", "confirmation_status": "confirmed",
 "decryption_reported_at": "2026-12-10T08:43:52.769759Z", "decryption_received_at": "2026-12-10T08:43:52.770204Z",
 "decryption_channel": "sms", "event_id": "EV-a27d5fb6bfd84da28645", "event_sha256": "209a…",
 "signer_id": "C006", "signer_key_id": "e820647f4426c356", "signature_status": "verified",
 "audit_chain_status": "verified", "checkpoint_status": "checkpoint_unavailable", "context_binding": "full",
 "session_started": false, "session_started_reported_at": null,
 "evidence_sources": ["frozen_assignment", "central_release_record", "centre_signed_audit_event"],
 "checks": [{"event_id": "EV-a27d…", "event_sha256": "209a…", "passed": true, "failures": [], "context_binding": "full"}],
 "anomalies": ["centre-reported decryption time precedes authorized release time (local clock)"]}
```
`counts` example: `{"assigned": 6, "distributed": 6, "token_issued": 2, "decryption_confirmed": 1,
"decryption_unconfirmed": 1, "decryption_rejected": 0, "session_started": 0}`.

No record contains tokens, shares, keys or question text.

## 3. Verified audit snapshots and checkpoints

```python
from backend.forensics.models import AuditSnapshot, ChainVerification, VerifiedEvent

snap: AuditSnapshot = reader.audit_snapshot("EX-...", actions={"package_decrypted"} | None, check_anchors=True)
chains: list[ChainVerification] = reader.checkpoint_verification("EX-...")
```
**How a snapshot is built:**
- All reads for one call happen inside one read transaction, so the result is a consistent snapshot.
- Every actor chain that touches the exam is verified **in full** before events are filtered to the exam.
  Events belonging to other exams are never returned.
- `snapshot_sha256` is a stable reference for idempotent processing: it changes whenever any included chain or event changes.

**Status fields** (each one is reported separately; none are merged into a single verdict):

| Field | Values |
|---|---|
| `ChainVerification.chain_status`, `VerifiedEvent.status` | `verified`, `invalid`, `unverified` |
| `checkpoint_status` | `verified`, `mismatch` (truncated or rewritten), `checkpoint_unavailable` |
| `anchor_status` | `verified`, `mismatch`, `blockchain_unavailable`, `not_anchored`, `not_configured` |
| `sync_status` | `local`, `synced`, `synchronization_pending`, `no_events` |

`blockchain_unavailable` and `checkpoint_unavailable` are **not** evidence of tampering.

An event is only `verified` when its own signature and hash verify **and** its chain verifies with no
checkpoint mismatch. If its own signature is fine but the chain does not verify, it is `unverified` and a reason is given.

**Other fields:**
- Each chain also reports `sequence_gaps`, `conflicts` (forks recorded at sync), `signer_key_id`,
  `length`, `head_sha256` and per-checkpoint `CheckpointCheck` entries (with `tx_hash` and `detail`).
- Each event carries `timestamp` (the actor's local clock, untrusted) and `received_at` (central).
- `AuditSnapshot.conflicts` lists the actual conflicting hashes.

## 4. GhostEvidence vault (`backend/forensics/vault.py`, D033)

```python
from backend.forensics.vault import EvidenceVault, Actor, EvidenceRecord
# errors: EvidenceNotFound(404) EvidenceForbidden(403) EvidenceInvalid(422) EvidenceTooLarge(413)

rec: EvidenceRecord = vault.store(exam_id, data: bytes, actor: Actor, *, declared_media_type=None,
                                  original_name=None, incident_id=None, kind="original",   # | "derived:text" | "derived:artifact"
                                  parent_evidence_id=None)
vault.metadata(exam_id, evidence_id, actor) -> EvidenceRecord
vault.list(exam_id, actor) -> list[EvidenceRecord]
vault.retrieve(exam_id, evidence_id, actor, *, purpose: str) -> bytes   # investigator only, purpose required
vault.verify(exam_id, evidence_id, actor) -> {"integrity_status": "intact" | "integrity_failure", ...}
vault.link_incident(exam_id, evidence_id, incident_id, actor) -> None
vault.custody(exam_id, evidence_id, actor) -> list[dict]
```
`EvidenceRecord` fields:
- identity: `evidence_id` (`EVD-<32 hex>`), `exam_id`, `kind`, `parent_evidence_id`;
- content: `sha256` (of the original bytes), `media_type` (sniffed from content), `declared_media_type`, `original_size`,
  `original_name` (metadata only);
- provenance: `collected_at`, `submitted_by`, `key_version`;
- links: `incident_ids`, `custody_entries`.

Who can do what:

| Operation | investigator | admin | ghostbrain |
|---|---|---|---|
| Original bytes | yes | no | no |
| Metadata, verify, custody | yes | yes | yes |
| Store derived artefacts | yes | yes | yes |

Behaviour:
- **Cross-exam:** looking up an item under the wrong exam behaves exactly like "not found", and is logged as a denied access.
- **Immutability:** records cannot be updated or deleted, and blobs are never overwritten. Storing the same bytes again creates a new record.
- **Plaintext:** never written to disk. Extracted text is stored as separate `derived:text` evidence, with `parent_evidence_id` pointing at the original.
- **Logging:** every operation, including denials, goes into `evidence_custody` and the signed central audit chain
  (`forensic_evidence`), without content.
- **Scope limitation:** the vault does **not** encrypt the rest of the central database (question bank, papers) at rest.

## 5. GhostTrace integration contract
The shared protocol is unchanged (`backend/core/interfaces.py`, v1.1.0):
```python
class ForensicInvestigator(Protocol):
    def investigate(self, leak: LeakSubmission, bank: Sequence[Question], papers: Sequence[Paper],
                    assignments: Sequence[CentreAssignment]) -> LeakReport: ...
```
M3 exposes `make_investigator()` in `backend/leak_intelligence/__init__.py`. M1 discovers it with
`backend.forensics.integration.load_investigator()` and wraps it with `GhostTraceAdapter`.

**Proposed optional extension (D034, M3 to confirm).** To receive release and audit evidence without breaking the protocol, also implement:
```python
def investigate_with_evidence(self, leak: LeakSubmission, inputs: ForensicInputs) -> LeakReport: ...
```
`ForensicInputs` (frozen dataclass) contains:
- `exam_id`, `exam_state`, `access_basis`, `taken_at`;
- `bank`, `papers`, `assignments`;
- `paper_membership[paper_id] -> question ids` and `paper_fingerprints[paper_id] -> paper_sha256`;
- `setter_portfolios[setter_id] -> question ids`;
- `release_evidence: ReleaseEvidenceReport` and `audit: AuditSnapshot`.

The adapter prefers this method when it exists. Otherwise it calls `investigate()` with the four standard arguments.

The adapter does **not** modify M3's algorithm or output. It:
- checks the exam scope (`leak.exam_id` must match the route);
- stores the submission in the vault;
- validates that the result is a `LeakReport` for this leak and exam;
- writes an audit entry (no content);
- returns `{report, adapter_mode, submission_evidence_id, evidence_context{release_evidence_sha256,
  audit_snapshot_sha256, access_basis}, interpretation}`.

**Contract review item for M3 (not changed unilaterally).** `PaperAttribution.posterior` and `credible_interval`
are named as calibrated Bayesian quantities. Heuristic scores must not be presented that way. Proposed additive v1.2.0 field:
`LeakReport.score_kind: "calibrated_posterior" | "heuristic_score"`, plus a calibration note in `limitations`.

## 6. GhostBrain integration contract (proposed; signatures not assumed)

```python
from backend.forensics.integration import ForensicContext, load_ghostbrain
brain = load_ghostbrain(context)  # make_ghostbrain(context=ctx) if accepted, else make_ghostbrain() then .bind(ctx)
```
What `ForensicContext` provides:
- **Read-only views:**
  - `exam_state(exam_id)`
  - `release_evidence(exam_id)`
  - `audit_snapshot(exam_id, actions=None)`
  - `checkpoint_verification(exam_id)`
- **`evidence: EvidencePort`**:
  - `store_derived(exam_id, parent_evidence_id, data, kind="derived:artifact", incident_id=None)`
  - `metadata`, `list`, `verify`, `link_incident`
  - no access to original bytes, no keys
- **`incidents: IncidentStore`**, append-only, from `backend.forensics.incidents`:
  - `open_incident(exam_id, *, dedup_key, kind, summary, actor) -> (incident_id, created)`: idempotent per `(exam_id, dedup_key)`.
  - `append(exam_id, incident_id, *, entry_type, idempotency_key, body, actor) -> (entry_id, created)`:
    - `entry_type` is one of `evidence_ref`, `correlation`, `timeline`, `recommendation`, `human_review` or `note`.
    - Re-sending the same key with the same body is a no-op; the same key with a different body is rejected.
  - `get(exam_id, incident_id, actor)` and `list(exam_id, actor)`.
- **Access to central-only data:** `forensic_inputs(exam_id, actor, grant_id=None)` is investigator-only and
  restricted before release (see §7).

Safety rules enforced by the incident store:
- Recommendations are always stored with `requires_human_authorization=true` and `executed=false`.
- `human_review` entries need an authenticated human role (admin or investigator). Recording a review executes nothing.
- Secret-like fields are rejected.
- GhostBrain has no handle to cancel exams, revoke credentials, alter assignments, override trustees, bypass the time lock,
  or accuse or penalise anyone. Operational actions remain M1 admin endpoints with separate authentication.
- Forensic conclusions are hypotheses with stated uncertainty, not findings of guilt.

HTTP routes (**live since D047**; previously 501). Roles per route are in docs/API_CONTRACTS.md "GhostBrain"; `assessments`, `hypotheses` and `security-events` were added:
- `POST` and `GET /api/v1/exams/{exam}/incidents`
- `GET /incidents/{id}`
- `POST /incidents/{id}/correlate`
- `GET /incidents/{id}/timeline`
- `GET /incidents/{id}/recommendations`
- `POST /incidents/{id}/reviews` (human)

## 7. HTTP API and authentication
Role tokens are in `data/central/api_tokens.json` and sent as `Authorization: Bearer …`. They are global per
deployment, not per exam. Exam scope is enforced by every query.

| Method | Path (`/api/v1/exams/{exam}/…`) | Role |
|---|---|---|
| GET | `forensics/release-evidence` | admin, investigator |
| GET | `forensics/audit-snapshot[?actions=a,b]` | admin, investigator |
| GET | `forensics/checkpoints` | admin, investigator |
| GET | `forensics/{bank,papers,assignments}` | investigator. **403 `pre_release_restricted`** before RELEASED unless `X-Forensic-Grant` is supplied |
| POST | `forensics/early-access` `{incident_id, reason, minutes≤240}` | admin. Returns `{grant_id, expires_at, scopes}`; audited |
| POST | `evidence[?incident_id=INC-…]` (raw body; headers `X-Original-Name`, `X-Declared-Media-Type`) | investigator. 413 over the size limit; PDFs are parsed in the sandbox |
| GET | `evidence`, `evidence/{id}`, `evidence/{id}/custody` | investigator, admin |
| GET | `evidence/{id}/content?purpose=…` | investigator. Returns `application/octet-stream`, `no-store`, `X-Evidence-SHA256` |
| POST | `evidence/{id}:verify` | investigator, admin |
| POST | `leaks` (`LeakSubmission`) | investigator. **501 `ghosttrace_not_integrated`** until M3 merges |

`forensics/papers` keeps its legacy `status: "released"`, which means a **token was issued**. It now also includes
`token_issued` and `decryption_confirmation` per paper. The dashboard keeps `releases` (issuance counts) and adds
`release_evidence` with the separate counts.

Example: upload a leaked PDF and read the extracted text.
```bash
INV="Authorization: Bearer $(jq -r .investigator data/central/api_tokens.json)"
curl -s -X POST "localhost:8000/api/v1/exams/EX-DEMO2026/evidence?incident_id=INC-leak0001" \
     -H "$INV" -H "X-Original-Name: leak.pdf" --data-binary @leak.pdf
# -> {"evidence": {"evidence_id": "EVD-…", "sha256": "…", "media_type": "application/pdf", …},
#     "extraction": {"status": "ok", "pages": 1, "text_chars": 131, "text_evidence_id": "EVD-…", "flags": [], …}}
curl -s "localhost:8000/api/v1/exams/EX-DEMO2026/evidence/EVD-…/content?purpose=question%20extraction" -H "$INV"
```

Local exam server (centre LAN): `/local/v1/{release, release/online, responses, connectivity, audit, sync}` now
require `X-Operator-Token`. The token is in `<data-dir>/operator_token` (0600), and its path is printed by `serve`.
Candidate session endpoints still use the candidate PIN and session id.

## 8. Known limitations
1. A centre-signed decryption event is an attestation, not hardware-backed proof.
2. Python in-process isolation is not a security boundary. Running M3 code in the same process could reach private
   attributes; the guarantees are at API level. Process isolation is a Phase 5 option.
3. Role tokens are deployment-wide bearer secrets, not per-exam or per-person identities.
4. The audit chain has a single writer per process. Two central system instances on one database will conflict;
   run one API process (one uvicorn worker).
5. `RLIMIT_AS` is not enforced on macOS. Memory there is bounded only by the CPU limit, the timeout and pypdf's own limits.
6. There is no OCR. Scanned PDFs return `ocr_required`.
7. The vault encrypts evidence only, not the central question database.
8. A centre that runs several exams shares one chain id. Separate local data directories per exam would fork that
   chain; this is recorded as a conflict.

## 9. Phase 5 coordination with M3 (2026-12-10)
**Update:** `m3/ghostbrain` @ feb2664 reached the remote late in Phase 5. It is trial-merged on `m1/phase5-m3-integration`; findings are in §10. The text below was written before then.
Before M3 merges, M3 needs to:
1. **Merge `m1/phase5-integration`.** It contains the fixes for 4 of the 5 failures M3 reported:
   - factory tests no longer assume GhostTrace is absent (D039);
   - Windows-safe secret-file protection, with platform-aware tests (D038);
   - simulation lead 150 s / `GHOST_SIM_LEAD_S` (D037).
   The fifth failure, the `investigate_with_evidence` signature mismatch, is M3-owned. The M1 adapter calls
   `investigate_with_evidence(leak: LeakSubmission, inputs: ForensicInputs) -> LeakReport`; please match it, or tell M1 which signature to use.
2. **Push `m3/ghostbrain`.** Once it's there, M1 will wire `make_investigator()` and `make_ghostbrain()` and finalise these
   from M3's **actual** interfaces (nothing is invented before then):
   - the GhostResponse factory, `CallerContext` authentication, signed action approvals, signed assignment
     verification (M1 already provides `verify_assignment_commitment` and Merkle proofs), and response-execution adapters;
   - GhostResponse stays **advisory**. Operational actions need M1-owned, separately authenticated human authorization.
3. **Uncertainty contract (proposed v1.2.0, not yet applied).** After reviewing M3's scoring, M1 will make
   `PaperAttribution.credible_interval` optional and add `score_kind: "heuristic_score" | "calibrated_posterior"`.
   Heuristic scores must not fill credible intervals with arbitrary ranges. This is a shared-contract change, so it
   needs M3's agreement and M4's frontend types to be regenerated.

## 10. M3 trial merge findings (feb2664, 2026-12-10)
- **Merge:** the only conflict was a trailing blank line in DECISIONS.md, resolved to M1's version. M3 code is unmodified.
- **GhostTrace wired:** `make_investigator()` → `/leaks`, verified over HTTP with the real investigator.
  - M3's actual `investigate_with_evidence(leak, bank, papers, assignments) -> (LeakReport, ForensicEvidenceBundle)` differs from M1's proposed `(leak, inputs)` form. The M1 adapter now dispatches on the **actual signature** (D042), not on the method name.
  - The bundle is central-only and may contain matched content, so it is **stored encrypted in the vault**. HTTP returns only `evidence_bundle_id`.
- **GhostBrain factory:** `make_ghostbrain(*, db_path, data_provider, evidence_dir, synthetic_mode=True)` is exported from `backend.leak_intelligence.brain`, and `load_ghostbrain` now looks there. Its defaults are an in-memory store plus a synthetic data provider, so `load_ghostbrain`:
  - **refuses** without a persistent `db_path`;
  - passes `synthetic_mode=False`;
  - injects `GatedExamDataProvider`, which reads only through `forensic_inputs` (release gate, grants, audit).
  
  Under D033 the `ghostbrain` role has no content access, so the provider **fails closed**. (Superseded: M3's `ProductionGhostBrainService` now receives M1's ForensicContext directly and the routes are live, §13.)
- **Needed from M3:** a `make_ghostbrain` that accepts `evidence_store` and `audit_adapter`, so M1's EvidencePort and the verified read-only audit can be injected. Without them, non-synthetic mode uses M3's `FailClosedProductionEvidenceStore` and the default `ReadOnlyAuditAdapter`.
- **GhostResponse:** `make_ghostresponse(brain, *, approval_verifier, execution_adapter, fairness_verifier)`. M3 defaults to `FailClosedApprovalVerifier` / `FailClosedExecutionAdapter`; both are left in place. No M1 approval verifier or execution adapter is wired yet, and building them (Ed25519 approvals against registered admin/trustee keys) is the next M1 task. GhostResponse is not exposed over HTTP. It stays advisory.
- **R19–R24:** (historical; now implemented with independent acceptance evidence, §14) M3's tests existed and passed. They stayed **pending** in the matrix until M3 requests the flip with evidence. R24 is additionally blocked on the uncertainty contract: M3's own limitation text says its posteriors use "synthetic statistical priors, not calibrated real-world probabilities". Even so, `credible_interval` is filled with a Beta approximation, and calibration (ECE/Brier) is measured only on synthetic benchmarks. Proposed v1.2.0: `score_kind`, plus an optional interval set only for calibrated posteriors. Needs M3's agreement.

## 11. M3 d107e5a integration (2026-12-10)
- **Adapter preference** (signature-checked): `investigate_forensic_details(leak, inputs)` → `investigate_with_evidence(leak, inputs)` → legacy 4-arg form → shared `investigate(...)` protocol (still supported; tested with a protocol-only investigator). The response carries `adapter_mode` (method actually called) and `adapter_signature`.
- **Scope validation** before anything is stored: report exam/leak, and every paper, centre, question and setter id must belong to the authorised exam's inputs; bundle exam/leak/report ids must match. Rejected reports store no bundle.
- **Bundle:** stored AES-GCM-encrypted in the vault (only `evidence_bundle_id` returned). Content is readable only by `investigator` with a stated purpose (admin/operator 403, other exam 404); no plaintext on disk (tested).
- **GhostBrain:** (historical, superseded by §13/D047) M3's `make_ghostbrain(context=...)` then failed closed on purpose and the routes stayed 501. M3 owns the constructor-level synthetic fallback and the question-bank cache isolation; M1 has not duplicated them.
- **Item 8 (M1 side, D044):** cryptographic approval verifier, authenticated CallerContext and signed assignment verification are implemented and tested against M3's real gateway. Not done: an authorised **execution** adapter (M3's fail-closed adapter stays; no real-world action surface exists to execute against) and wiring GhostResponse to HTTP.
- **Uncertainty contract:** (historical; v1.2.0 is now applied, §14) was not applied at d107e5a. M3's d107e5a limitation text now states that "posterior-shaped fields are not calibrated real-world probabilities", which supports the v1.2.0 proposal (`score_kind`, interval optional and set only for calibrated posteriors). It remains a shared-contract change awaiting M3's explicit sign-off and M4's type regeneration.
- **(Resolved in 3825eb2.)** `tests/leak_intelligence/test_forensic_integration.py` asserted `adapter_mode == "investigate_with_evidence"` in two tests, while the adapter now calls the preferred `investigate_forensic_details` as requested. M1 did not edit M3's tests; please update both assertions to `"investigate_forensic_details"`. Also update the `ForensicInputs` limitation text: signed assignment verification is now included (`inputs.assignment_verification`).

## 12. GhostForge forensic data for M3 (backend is the source of truth)
`data/ghostforge/<exam>/restricted/forensic_index.json` (CENTRAL-ONLY, scope `candidate_papers`) is an offline export. M3 should read the live backend instead; every field maps to existing gated sources:

| forensic_index.json | Backend source (investigator, release-gated D035) |
|---|---|
| `questions{qid: topic_id, setter_id, stem}` | `GET /forensics/bank`; `ForensicInputs.bank` |
| `setter_portfolios` | `ForensicInputs.setter_portfolios` |
| `papers{pid: question_ids}` (ordered) | `GET /forensics/papers` (`question_ids`, `paper_sha256`); `ForensicInputs.paper_membership`, `paper_fingerprints` |
| `question_to_papers` | derived from membership (GhostTrace builds its own index) |
| `question_exposure` | derived; aggregate also in `/analytics/papers` |
| (not in export) candidate vs distributed | `GET /forensics/papers` `status`: `unselected` / `selected` / `released` + `centre_id`; `ForensicInputs.assignments` (selected_paper_id per centre), `release_evidence`, `assignment_verification` (signed root + per-centre proofs) |

The backend version distinguishes candidate papers from papers actually selected, distributed and released; the export cannot.

## 13. GhostBrain HTTP integration (D047, 2026-12-10)
The 7 documented routes now call M3's `ProductionGhostBrainService` (via `load_ghostbrain(context)`); `assessments`, `hypotheses` and `security-events` were added. The contract is in docs/API_CONTRACTS.md ("GhostBrain"). M1-side guarantees:
- server-side identity;
- evidence-byte binding;
- incident-scoped grants;
- exam scoping;
- redacted admin views;
- fail-closed availability.

Persistence is M1's `IncidentStore`. Audit, checkpoint, assignment and decryption verification states are reported separately (`audit_verification` from M3; `assignment_verification` in ForensicInputs). GhostResponse is not on HTTP; nothing executes.

## 14. Final consolidation (D048, 2026-12-10, `m1/final-integration`)
- **Schema v1.2.0** is applied end to end (see docs/SCHEMA_V1_2_MIGRATION.md "Migration status").
- **GhostTrace** fixes and the R19–R24 acceptance evidence are in docs/GHOSTTRACE_ACCEPTANCE.md. The harness is independent: it uses a GhostForge world, development and held-out seeds, and known ground truth.
- **Hardening verified by tests** (3825eb2 plus M1):
  - Matching and caching:
    - exam-scoped question matching and a cache keyed on the full canonical bank (`test_index_cache_tracks_exam_scope_and_question_content`, `test_concurrent_index_cache_requests_keep_exam_content_isolated`);
    - report-id scope validation (`test_out_of_scope_report_or_bundle_rejected_and_not_stored`) and collision-free report ids (`test_report_ids_are_distinct_and_bounded_for_long_leak_ids`).
  - Assignment verification: signed, invalid and unavailable cases (`test_assignment_verification_status_is_reported_without_inferring_guilt`, adapter test).
  - Evidence vault:
    - the evidence bundle is vaulted, AES-GCM encrypted, and has no plaintext on disk (`test_no_plaintext_or_key_in_db_or_blob`);
    - original-hash binding (`test_evidence_binding_substitution_and_scope`);
    - cross-exam access looks like not-found (`test_cross_exam_access_looks_like_not_found`);
    - role and purpose checks (`test_role_authorization`, `test_store_retrieve_roundtrip_and_metadata`).
  - GhostBrain:
    - restart persistence over HTTP (`test_full_workflow_persistence_replay_review_and_redaction`);
    - grant expiry (`test_expired_grant_denied`) and incident binding (`test_pre_release_requires_grant_for_this_incident`).
- **GhostResponse** is unchanged and advisory, with no HTTP route. Its hardening tests pass: approval binding and replay, concurrent dispatch, restart reconciliation, unknown-outcome reconciliation, global-fairness and trusted-assignment requirements, and prohibited high-impact actions.

