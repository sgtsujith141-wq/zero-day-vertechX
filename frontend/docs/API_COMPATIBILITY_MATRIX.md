# Frontend ↔ Backend Endpoint Compatibility Matrix (`v1.1.0` + `v1.2.0` migration prep / `forensic-1.0.0`)

Verified against `origin/m1/phase5-m3-integration` (`3711c36`) and `origin/m3/ghostbrain` (`8acabde` / `schema v1.2.0`).

| Method & Path | Owner | Auth Boundary | Frontend Adapter Method | Reconciliation Status |
|---|---|---|---|---|
| `GET /health` | M1 | Public | `httpExamLifecycle.getHealth()` | Existing contract compatible |
| `GET /api/v1/schemas`, `/{name}` | M1 | Public | `httpExamLifecycle.listSchemas()` | Existing contract compatible |
| `GET /api/v1/trust-anchors` | M1 | Public | `httpExamLifecycle.getTrustAnchors()` | Existing contract compatible |
| `POST /api/v1/exams` (`{exam_id, release_at}`), `POST /close` | M1 | Admin Bearer | `httpExamLifecycle.createExam()`, `closeExam()` | Adapter reconciled to `release_at`; not yet live-tested |
| `GET /api/v1/exams/{id}` & `/readiness`, `/dashboard` | M1 | Public | `httpExamLifecycle.getReadiness()`, `getDashboard()` | Existing contract compatible |
| `POST /api/v1/exams/{id}/papers:generate` & `GET /analytics/papers` | M1/M2 | Admin Bearer / Public | `httpExamLifecycle.generatePapers()`, `getPaperAnalytics()`, `httpServices.fairness.getFairnessReport()` | Adapter reconciled (`/fairness` -> `/analytics/papers`); not yet live-tested |
| `POST /api/v1/exams/{id}/papers:ingest`, `:synthetic` | M1/M2 | Admin Bearer | `httpExamLifecycle.ingestPapers()`, `seedSynthetic()` | Existing contract compatible |
| `GET/POST /api/v1/centres` | M1 | Public / Admin Bearer | `httpServices.centres`, `httpExamLifecycle.registerCentre()` | Existing contract compatible |
| `POST /api/v1/exams/{id}/allocation` | M1 | Admin Bearer | `httpExamLifecycle.allocateGroups()` | Existing contract compatible |
| `GET/POST /api/v1/exams/{id}/selection/{c}` & `:finalize` | M1 | Centre Ed25519 / Admin | `httpServices.release`, `httpExamLifecycle.finalizeSelection()` | Awaiting trusted signing integration |
| `POST /assignments:freeze`, `GET /commitment`, `GET /assignments:verify`, `POST /:verify-proof` | M1 | Admin / Public / Investigator | `httpExamLifecycle.*Commitment*()`, `verifyAssignments()`, `verifyAssignmentProof()` | Existing contract compatible |
| `POST /distribute`, `GET /packages/{c}` | M1 | Admin Bearer / Centre Ed25519 | `httpExamLifecycle.distributePackages()` | Awaiting trusted signing integration |
| `GET/POST /approvals/statement`, `/approvals` | M1 | Public / Trustee-signed | `httpServices.trustee`, `httpExamLifecycle.getApprovalStatement()` | Awaiting trusted signing integration |
| `POST /release/{c}`, `POST /release/{c}/offline-token` | M1 | Centre Ed25519 / Operator | `httpServices.release.*` | Awaiting trusted signing / live test |
| `GET/POST /chain`, `:anchor`, `:checkpoint`, `/audit/sync`, `GET /audit` | M1 | Public / Admin / Centre / Investigator | `httpExamLifecycle.*Chain*()`, `httpServices.audit.listAuditEvents()` | Adapter reconciled (`{ events }` envelope decoded) |
| `GET /api/v1/exams/{id}/compliance` | M1 | Public | `httpServices.compliance` | Existing contract compatible |
| `GET /forensics/*`, `POST /forensics/early-access` (`{incident_id, reason, minutes}`) | M1 | Investigator + `X-Forensic-Grant` / Admin | `httpExamLifecycle.getForensicScope()`, `issueForensicGrant()` | Adapter reconciled to `minutes` (`EarlyAccessIn`) |
| `POST/GET /evidence`, `/{eid}:verify`, `/custody`, `/content?purpose=` | M1 | Investigator / Admin | `httpExamLifecycle.*Evidence*()` | Existing contract compatible |
| `POST /api/v1/exams/{id}/leaks` | M3 | Investigator Bearer | `httpServices.forensic.submitLeakInvestigation()` | Awaiting schema v1.2.0 migration (`8acabde`) |
| All 10 GhostBrain D047 routes (`/incidents*`, `/correlate`, `/security-events`, `/timeline`, `/assessments`, `/hypotheses`, `/recommendations`, `/reviews`) | M1/M3 | Investigator / Admin / Centre | `httpExamLifecycle.*Incident*()`, `httpServices.incidents.listIncidents()`, `submitIncidentReview()` | Adapter reconciled (`{ incidents }` envelope decoded); not yet live-tested |
| `GET /local/v1/status`, `/responses`, `/audit`; `POST /release`, `/release/online`, `/connectivity`, `/sync` | M1 | `X-Operator-Token` (in-memory only) | `LocalOperatorBridge`, `httpExamLifecycle` | Existing contract compatible |
| `POST /local/v1/sessions`, `GET /paper`, `PUT /responses`, `POST /submit` | M1 | Candidate session ID (`sid`) | `httpExamLifecycle.*Candidate*()`, `ExamConsoleAdapter` | Existing contract compatible |
| `/api/v1/auth/*` (Login, OTP, Session, Refresh, Logout, Reauth) | M1 | Public / Bearer | `AUTH_API_CONTRACT.md` (`httpServices.auth` fails closed 501) | Awaiting M1 implementation |
| `/api/v1/exams/{id}/setter/*` (Portfolio, Questions, Review, Finalize) | M1 | Setter Bearer | `SETTER_API_CONTRACT.md` (`httpServices.generation` draft routes fail closed 501) | Awaiting M1 implementation |
| `/api/v1/exams/{id}/centres/{c}/candidates` (Central Roster) | M1 | Centre Supt / Authority Bearer | `CANDIDATE_ROSTER_API_CONTRACT.md` | Awaiting M1 implementation |

## Error & Uncertainty Handling Rules
- `ApiHttpError` classifies HTTP `401`, `403`, `404`, `409`, `422`, `501`, `503`, and `408`/`AbortError` (`timeout`) with **zero mock fallback** in `live` mode (`livePendingError` rejects unimplemented routes explicitly with `501`).
- `GhostTracePage` distinguishes `scoreKind === 'calibrated_posterior'` vs `scoreKind === 'heuristic_score'` per `D046` without fabricating intervals or probability percentages.
