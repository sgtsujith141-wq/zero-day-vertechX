# API and data contracts — v1.0.0

Owner: Member 1. Source of truth: `backend/schemas/models.py` (Pydantic) →
generated `backend/schemas/json/<Name>.v1.json` (JSON Schema) and `tests/fixtures/*.json`.

## Versioning
- Every object carries `schema_version: "1.0.0"`; unknown fields are rejected (`extra=forbid`).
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
| `LeakReport` | CENTRAL-ONLY | one match per item; ≤3 papers; posterior ∈ credible interval |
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

### Implemented (Phase 1)
| Method | Path | Response |
|---|---|---|
| GET | `/health` | `{status, api_version, schema_version, database, db_migration}` |
| GET | `/api/v1/schemas` | `{schema_version, schemas: [names]}` |
| GET | `/api/v1/schemas/{name}` | JSON Schema; 404 if unknown |

### Planned (NOT implemented — contract for M4 to mock with fixtures)
| Method | Path | Body → Response | Owner |
|---|---|---|---|
| POST | `/api/v1/exams/{exam}/papers:generate` | `{seed}` → `{count, report: FairnessReport}` | M1 wiring M2 |
| GET | `/api/v1/exams/{exam}/fairness` | → `FairnessReport` | M1 wiring M2 |
| POST | `/api/v1/exams/{exam}/assignments:freeze` | → `AssignmentCommitment` | M1 |
| GET | `/api/v1/exams/{exam}/assignments/{centre}/proof` | → `{leaf, proof[], root}` | M1 |
| GET | `/api/v1/centres` | → `Centre[]` | M1 |
| GET | `/api/v1/exams/{exam}/packages/{centre}` | → `EncryptedPackage` | M1 |
| POST | `/api/v1/exams/{exam}/approvals` | `TrusteeApproval` → `{quorum_reached}` | M1 |
| GET | `/api/v1/exams/{exam}/approvals` | → `TrusteeApproval[]` | M1 |
| POST | `/api/v1/exams/{exam}/release/{centre}` | → `ReleaseToken` (409 before T / no quorum) | M1 |
| GET | `/api/v1/exams/{exam}/release/{centre}/offline-token` | → `{token_b64, bytes}` | M1 |
| GET | `/api/v1/exams/{exam}/audit` | → `AuditEvent[]` | M1 |
| POST | `/api/v1/exams/{exam}/leaks` | `LeakSubmission` → `LeakReport` | M1 wiring M3 |
| GET | `/api/v1/exams/{exam}/dashboard` | → summary dict | M1 |
| GET | `/api/v1/exams/{exam}/compliance` | → `ComplianceResult` | M1 |

Errors: FastAPI default `{detail}`; 422 validation, 404 unknown, 409 state conflict (e.g. before T).
