# Testing and requirement traceability

```bash
.venv/bin/pytest                 # all tests; pending requirements show as SKIPPED
.venv/bin/python -m backend.schemas.export --check   # generated schemas/fixtures in sync
```

Rules: a requirement is **pending** until the test file listed below exists and passes end-to-end.
**Skipped is never passed.** Status here must match `tests/requirements_matrix.py`
(enforced by `tests/test_requirements_traceability.py::test_matrix_in_sync_with_docs`).
Each owner puts tests under `tests/<module>/`.

## Traceability matrix (R01–R28)

"Foundation coverage" = schema-level checks that exist now; they do **not** satisfy the requirement.

| ID | Requirement | Owner | Planned test | Foundation coverage (Phase 1) | Status |
|---|---|---|---|---|---|
| R01 | 500 centres | M1 | tests/integration/test_scale.py | constant `NUM_CENTRES`; `CentreId` C001–C999 format | pending |
| R02 | 100 offline at release | M1 | tests/release/test_offline_release.py | `Centre.connectivity_at_release` | pending |
| R03 | 3,000 questions, 10 topics | M2 | tests/paper_engine/test_bank.py | id formats, constants | pending |
| R04 | 40 setters × exactly 75 | M2 | tests/paper_engine/test_bank.py | `SetterId` S01–S40 | pending |
| R05 | 90 unique, 9/topic, 1 mark | M2 | tests/paper_engine/test_generation.py | `Paper`/`DistributedPaper` validators (tested) | pending |
| R06 | ≤6 per setter per paper | M2 | tests/paper_engine/test_generation.py | `Paper.setter_counts` validator (tested) | pending |
| R07 | Distinct papers | M2 | tests/paper_engine/test_generation.py | `paper_sha256` field | pending |
| R08 | Rasch spread ≤0.5 at θ=−1,0,+1 | M2 | tests/paper_engine/test_fairness.py | `FairnessReport` cannot claim pass with spread >0.5 (tested) | pending |
| R09 | Difficulty balance, setter exposure | M2 | tests/paper_engine/test_fairness.py | overlap/reuse fields in `FairnessReport` | pending |
| R10 | 1,500 candidates, blind select, freeze 500, unselected unexposed | M1 | tests/integrity/test_selection.py | `CentreAssignment` validators (tested) | pending |
| R11 | 5 trustees, ≥3 approvals | M1 | tests/security/test_trustees.py | `TrusteeApproval`, token needs 3 distinct trustees | pending |
| R12 | Valid centre credential | M1 | tests/security/test_centre_credential.py | `Centre.credential_commitment` | pending |
| R13 | No decrypt before T under full trustee+centre collusion | M1 | tests/security/test_time_lock.py | design only (ARCHITECTURE §4) | pending |
| R14 | Offline payload ≤200 B | M1 | tests/release/test_offline_release.py | token **byte layout** 99 B / 132 B Base64 (tests/test_token_codec.py) — no crypto content yet | pending |
| R15 | Retrieval during connectivity failure | M1 | tests/release/test_offline_release.py | none | pending |
| R16 | Token components authenticated + bound | M1 | tests/security/test_token_binding.py | commitment fields in `EncryptedPackage` | pending |
| R17 | Verifiable assignment integrity | M1 | tests/integrity/test_merkle.py | `AssignmentCommitment` model | pending |
| R18 | Trustworthy accountability | M1 | tests/integrity/test_audit_chain.py | `AuditEvent` model; `audit_events` table | pending |
| R19 | Leaks of 20–90 questions | M3 | tests/leak_intelligence/test_matching.py | `LeakSubmission` length bounds | pending |
| R20 | Partial/altered, ≤10% word edits | M3 | tests/leak_intelligence/test_matching.py | `LeakItemMatch.estimated_word_edit_fraction` | pending |
| R21 | Fabricated, ≤20% decoys | M3 | tests/leak_intelligence/test_decoys.py | `estimated_decoy_fraction` | pending |
| R22 | Setter-memory leaks | M3 | tests/leak_intelligence/test_attribution.py | `SetterAttribution` | pending |
| R23 | Mixed sources, ≤3 papers | M3 | tests/leak_intelligence/test_attribution.py | `paper_attributions` max 3 | pending |
| R24 | Attribution with uncertainty | M3 | tests/leak_intelligence/test_attribution.py | posterior ∈ credible interval validator | pending |
| R25 | Protected metadata separated | M1 | tests/security/test_package_contents.py | `QuestionContent`/`DistributedPaper` schemas exclude answer, difficulty, setter (tested) | pending |
| R26 | Established crypto libs only | M1 | tests/security/test_primitives.py | dependencies declared | pending |
| R27 | Not local-clock-only | M1 | tests/security/test_time_lock.py | design only | pending |
| R28 | Dashboard + compliance report | M1+M4 | tests/integration/test_compliance.py | `ComplianceResult` overall-status validator (tested) | pending |

## Foundation tests (implemented, Phase 1)
| File | Covers |
|---|---|
| tests/test_api_health.py | `/health`, schema endpoints, DB init + idempotent migrations |
| tests/test_schemas.py | every fixture validates (Pydantic + JSON Schema + lossless round trip), generated files current, invariant rejections, no protected fields in distributable schemas |
| tests/test_token_codec.py | token layout 99 B raw / 132 B Base64, round trip, length rejection |
| tests/test_requirements_traceability.py | 28 pending requirements reported as skipped; doc/matrix sync |
