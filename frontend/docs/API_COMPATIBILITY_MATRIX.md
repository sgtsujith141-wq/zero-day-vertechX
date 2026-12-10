# Frontend ↔ Backend Endpoint Compatibility Matrix (`v1.1.0` + `v1.2.0` draft / `forensic-1.0.0`)

Verified against `origin/m1/phase5-m3-integration` (`3711c36`) and `origin/m1/schema-v1.2.0` (`28aac11`).

| Method & Path | Owner | Auth Boundary | Frontend Adapter Method | Live Mode Behavior |
|---|---|---|---|---|
| `GET /health` | M1 | Public | `httpExamLifecycle.getHealth()` | Returns service + time-service health |
| `GET /api/v1/schemas`, `/{name}` | M1 | Public | `httpExamLifecycle.listSchemas()` | Lists JSON Schema versions |
| `GET /api/v1/trust-anchors` | M1 | Public | `httpExamLifecycle.getTrustAnchors()` | Returns authority/coordinator/trustee public keys |
| `POST /api/v1/exams` | M1 | Admin Bearer | `httpExamLifecycle.createExam()` | Creates exam record |
| `GET /api/v1/exams/{id}` & `/readiness` | M1 | Public | `httpExamLifecycle.getReadiness()` | Reads lifecycle & centre readiness |
| `POST /api/v1/exams/{id}/papers:generate` | M1/M2 | Admin Bearer | `httpExamLifecycle.generatePapers()` | Runs constraint solver (`seed`), protected by single-flight UI lock + elapsed timer + no retry on timeout |
| `GET /api/v1/exams/{id}/analytics/papers` | M1/M2 | Public / Admin | `httpExamLifecycle.getPaperAnalytics()` | Retrieves live paper pool + spread analytics |
| `POST /api/v1/exams/{id}/papers:ingest` | M1/M2 | Admin Bearer | `httpExamLifecycle.ingestPapers()` | Validates M2 output via M1 `paper_gate` |
| `POST /api/v1/exams/{id}/papers:synthetic` | M1 | Admin Bearer | `httpExamLifecycle.seedSynthetic()` | Server synthetic fixtures when enabled |
| `POST /api/v1/exams/{id}/allocation` | M1 | Admin Bearer | `httpExamLifecycle.allocateGroups()` | Runs candidate-group allocation |
| `GET/POST /api/v1/exams/{id}/selection/{c}` | M1 | Centre Ed25519 | `httpServices.release` / `httpExamLifecycle` | Blind selection view & signed label submit |
| `POST /api/v1/exams/{id}/selection:finalize` | M1 | Admin Bearer | `httpExamLifecycle.finalizeSelection()` | Finalizes centre selections |
| `POST /api/v1/exams/{id}/assignments:freeze` | M1 | Admin Bearer | `httpExamLifecycle.freezeAssignments()` | Produces signed `AssignmentCommitment` |
| `GET /api/v1/exams/{id}/assignments/commitment` | M1 | Public | `httpExamLifecycle.getCommitment()` | Returns Merkle root commitment |
| `GET /api/v1/exams/{id}/assignments/{c}/proof` | M1 | Centre Ed25519 | `httpExamLifecycle.getAssignmentProof()` | Returns `AssignmentProof` |
| `POST /api/v1/exams/{id}/assignments:verify-proof` | M1 | Public | `httpExamLifecycle.verifyAssignmentProof()` | Verifies centre Merkle inclusion proof |
| `POST /api/v1/exams/{id}/distribute` | M1 | Admin Bearer | `httpExamLifecycle.distributePackages()` | Encrypts & distributes `EncryptedPackage` |
| `GET /api/v1/exams/{id}/approvals/statement` & `/approvals` | M1 | Public / Trustee-signed | `httpServices.trustee` / `httpExamLifecycle` | Reads/submits 3-of-5 `TrusteeApproval` |
| `POST /api/v1/exams/{id}/release/{c}` | M1 | Centre Ed25519 | `httpServices.release.attemptOnlineRelease()` | Returns `ReleaseToken` (`409` before `T`) |
| `POST /api/v1/exams/{id}/release/{c}/offline-token` | M1 | Admin / Operator Bearer | `httpServices.release.issueOfflineReleaseToken()` | Returns `token_b64` & optional `qr_svg` |
| `GET/POST /api/v1/exams/{id}/chain`, `:anchor`, `:checkpoint` | M1 | Public / Admin | `httpExamLifecycle.getChainStatus()`, `anchorChain()`, `checkpointAudit()` | Reads & anchors audit hash chain |
| `GET /api/v1/exams/{id}/dashboard` & `/compliance` | M1 | Public | `httpExamLifecycle.getDashboard()`, `httpServices.compliance` | Includes 7-stage `release_evidence` |
| `GET /api/v1/exams/{id}/forensics/{papers,bank,assignments}` | M1 | Investigator Bearer (+ `X-Forensic-Grant` pre-release) | `httpExamLifecycle.getForensicScope()` | Enforces `403 pre_release_restricted` before T |
| `POST /api/v1/exams/{id}/forensics/early-access` | M1 | Admin Bearer | `httpExamLifecycle.issueForensicGrant()` | Issues scoped time-limited `X-Forensic-Grant` |
| `POST/GET /api/v1/exams/{id}/evidence`, `/{eid}:verify`, `/custody`, `/content` | M1 | Investigator / Admin (content investigator-only + `purpose`) | `httpExamLifecycle.*Evidence*()` | Enforces PDF intake status (`ok`, `ocr_required`, `rejected`) |
| `POST /api/v1/exams/{id}/leaks` | M3 | Investigator Bearer | `httpServices.forensic.submitLeakInvestigation()` | Wired when M3 `make_investigator()` present; otherwise HTTP `501` |
| `POST/GET /api/v1/exams/{id}/incidents` (D047) | M1/M3 | Admin / Investigator Bearer | `httpExamLifecycle.createIncident()`, `listIncidents()`, `getIncident()` | Creates, lists, and reads incident envelopes (redacted for admin) |
| `POST /api/v1/exams/{id}/incidents/{inc}/correlate` (D047) | M1/M3 | Investigator Bearer (+ `X-Forensic-Grant`) | `httpExamLifecycle.correlateIncident()` | Correlates uploaded leak evidence (`executed: false`) |
| `POST /api/v1/exams/{id}/security-events` (D047) | M1/M3 | Centre / Admin / Investigator | `httpExamLifecycle.postSecurityEvent()` | Persists telemetry event with provenance (`executed: false`) |
| `GET /api/v1/exams/{id}/incidents/{inc}/{timeline,assessments,hypotheses,recommendations}` (D047) | M1/M3 | Investigator Bearer | `httpExamLifecycle.getIncident*()` | Retrieves advisory timeline, risk, hypotheses, and recommendations |
| `POST /api/v1/exams/{id}/incidents/{inc}/reviews` (D047) | M1/M3 | Investigator / Admin Bearer | `httpExamLifecycle.submitIncidentReview()` | Records human decision (`accepted`, `rejected`, `needs_more_evidence`; `executed: false`) |
| `/local/v1/*` | M1 | `X-Operator-Token` | `LocalOperatorBridge` | Runtime in-memory operator token only |

## Error & Uncertainty Handling Rules
- `ApiHttpError` classifies HTTP `401` (`unauthorized`), `403` (`forbidden`), `404` (`not_found`), `409` (`conflict`), `422` (`validation_error`), `501` (`not_implemented`), `503` (`service_unavailable`), and `408`/`AbortError` (`timeout`) with zero mock fallback in `live` mode.
- `GhostTracePage` distinguishes `scoreKind === 'calibrated_posterior'` (renders posterior + 95% CI) from `scoreKind === 'heuristic_score'` or uncalibrated outputs (renders `heuristic` + uncalibrated warning without fabricating a 95% CI).
