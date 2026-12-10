# Frontend ↔ Backend Endpoint Compatibility Matrix (`v1.1.0` + `v1.2.0` draft / `forensic-1.0.0`)

Verified against `origin/m1/phase5-m3-integration` (`3711c36`) and `origin/m1/schema-v1.2.0` (`28aac11`).

| Method & Path | Owner | Auth Boundary | Frontend Adapter Method | Live / Pending Behavior |
|---|---|---|---|---|
| `GET /health` | M1 | Public | `httpExamLifecycle.getHealth()` | Service + time-service health |
| `GET /api/v1/schemas`, `/{name}` | M1 | Public | `httpExamLifecycle.listSchemas()` | JSON Schema versions (`1.1.0` / `1.2.0` draft) |
| `GET /api/v1/trust-anchors` | M1 | Public | `httpExamLifecycle.getTrustAnchors()` | Authority/coordinator/trustee public keys |
| `POST /api/v1/exams`, `POST /exams/{id}/close` | M1 | Admin Bearer | `httpExamLifecycle.createExam()`, `closeExam()` | Exam creation & confirmed close |
| `GET /api/v1/exams/{id}` & `/readiness`, `/dashboard` | M1 | Public | `httpExamLifecycle.getReadiness()`, `getDashboard()` | Lifecycle & 7-stage `release_evidence` |
| `POST /api/v1/exams/{id}/papers:generate` & `GET /analytics/papers` | M1/M2 | Admin Bearer / Public | `httpExamLifecycle.generatePapers()`, `getPaperAnalytics()` | Single-flight UI lock + 95s timeout + no auto-retry |
| `POST /api/v1/exams/{id}/papers:ingest`, `:synthetic` | M1/M2 | Admin Bearer | `httpExamLifecycle.ingestPapers()`, `seedSynthetic()` | Server validation & gating |
| `GET/POST /api/v1/centres` | M1 | Public / Admin Bearer | `httpServices.centres`, `httpExamLifecycle.registerCentre()` | 500-centre registry |
| `POST /api/v1/exams/{id}/allocation` | M1 | Admin Bearer | `httpExamLifecycle.allocateGroups()` | Disjoint 3-paper allocation |
| `GET/POST /api/v1/exams/{id}/selection/{c}` & `:finalize` | M1 | Centre Ed25519 / Admin | `httpServices.release`, `httpExamLifecycle.finalizeSelection()` | Anonymous A/B/C selection & lock |
| `POST /assignments:freeze`, `GET /commitment`, `GET /assignments:verify`, `POST /:verify-proof` | M1 | Admin / Public / Investigator | `httpExamLifecycle.*Commitment*()`, `verifyAssignments()`, `verifyAssignmentProof()` | GhostLedger Merkle commitment verification |
| `POST /distribute`, `GET /packages/{c}` | M1 | Admin Bearer / Centre Ed25519 | `httpExamLifecycle.distributePackages()` | Encrypted bundle distribution |
| `GET/POST /approvals/statement`, `/approvals` | M1 | Public / Trustee-signed | `httpServices.trustee`, `httpExamLifecycle.getApprovalStatement()` | 3-of-5 trustee quorum approvals |
| `POST /release/{c}`, `POST /release/{c}/offline-token` | M1 | Centre Ed25519 / Operator | `httpServices.release.*` | Server-gated release tokens & QR/SMS |
| `GET/POST /chain`, `:anchor`, `:checkpoint`, `/audit/sync`, `GET /audit` | M1 | Public / Admin / Centre / Investigator | `httpExamLifecycle.getChainStatus()`, `anchorChain()`, `checkpointAudit()`, `syncCentreAudit()` | Append-only hash chain & external anchor status |
| `GET /api/v1/exams/{id}/compliance` | M1 | Public | `httpServices.compliance` | R01–R28 requirement evaluation |
| `GET /forensics/{papers,bank,assignments,release-evidence,audit-snapshot,checkpoints}`, `POST /forensics/early-access` | M1 | Investigator + `X-Forensic-Grant` / Admin | `httpExamLifecycle.getForensicScope()`, `issueForensicGrant()` | Pre-release `403 pre_release_restricted` & scoped grants |
| `POST/GET /evidence`, `/{eid}:verify`, `/custody`, `/content?purpose=` | M1 | Investigator / Admin | `httpExamLifecycle.*Evidence*()` | PDF `ok` / `ocr_required` / `rejected` intake & audited retrieval |
| `POST /api/v1/exams/{id}/leaks` | M3 | Investigator Bearer | `httpServices.forensic.submitLeakInvestigation()` | Schema v1.2.0 `heuristic_score` vs `calibrated_posterior` |
| All 10 GhostBrain D047 routes (`/incidents*`, `/correlate`, `/security-events`, `/timeline`, `/assessments`, `/hypotheses`, `/recommendations`, `/reviews`) | M1/M3 | Investigator / Admin / Centre | `httpExamLifecycle.*Incident*()`, `submitIncidentReview()` | Advisory decisions (`accepted`, `rejected`, `needs_more_evidence`; `executed: false`) |
| `GET /local/v1/status`, `/responses`, `/audit`; `POST /release`, `/release/online`, `/connectivity`, `/sync` | M1 | `X-Operator-Token` (in-memory only) | `LocalOperatorBridge`, `httpExamLifecycle` | Trusted local centre examination server |
| `POST /local/v1/sessions`, `GET /paper`, `PUT /responses`, `POST /submit` | M1 | Candidate session ID (`sid`) | `httpExamLifecycle.*Candidate*()`, `ExamConsoleAdapter` | Candidate auth, paper delivery, autosave, submit |
| Pending Auth / Setter / Roster APIs | M1 (Pending) | Bearer / Role-scoped | `mockServices.auth`, `mockServices.generation` | Mock only until Member 1 exposes endpoints |
