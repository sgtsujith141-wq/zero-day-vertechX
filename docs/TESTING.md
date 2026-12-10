# Testing and requirement traceability

```bash
.venv/bin/pytest                                   # everything (pending requirements show as SKIPPED)
.venv/bin/pytest tests/security                    # Phase 2 cryptographic security
.venv/bin/python -m backend.schemas.export --check # generated schemas/fixtures in sync
.venv/bin/python -m tests.render_matrix            # re-render the matrix below after editing tests/requirements_matrix.py
```

Rules: a requirement is **implemented** only when its acceptance test exists and passes.
**Skipped is never passed; partial is not complete.** The table below is generated from
`tests/requirements_matrix.py` (enforced by `tests/test_requirements_traceability.py`).
M2 (R03–R09) and M3 (R19–R24) statuses are changed only by their owners; M1 integration with
synthetic fixtures never counts toward them.

## Traceability matrix (R01–R28)

<!-- MATRIX:BEGIN -->
| ID | Requirement | Owner | Acceptance test | Status | Evidence |
|---|---|---|---|---|---|
| R01 | 500 examination centres | M1 | tests/integration/test_simulation.py | **pending** |  |
| R02 | 100 centres offline at release | M1 | tests/integration/test_simulation.py | **pending** |  |
| R03 | 3,000 questions across 10 topics | M2 | tests/paper_engine/test_bank.py | **pending** |  |
| R04 | 40 setters contribute exactly 75 questions each | M2 | tests/paper_engine/test_bank.py | **pending** |  |
| R05 | 90 unique questions per paper, exactly 9 per topic, 1 mark each | M2 | tests/paper_engine/test_generation.py | **pending** |  |
| R06 | At most 6 questions from any setter per paper | M2 | tests/paper_engine/test_generation.py | **pending** |  |
| R07 | Papers are distinct | M2 | tests/paper_engine/test_generation.py | **pending** |  |
| R08 | Rasch expected-score spread <= 0.5 at abilities -1, 0, +1 | M2 | tests/paper_engine/test_fairness.py | **pending** |  |
| R09 | Difficulty-balanced papers with controlled setter exposure and overlap | M2 | tests/paper_engine/test_fairness.py | **pending** |  |
| R10 | 1,500 candidates (3/centre), blind selection, 500 frozen before distribution; unselected never exposed | M1 | tests/integrity/test_selection.py | **pending** |  |
| R11 | Five independent trustees; at least three approvals required | M1 | tests/security/test_trustees.py | **implemented** | 5 independent Ed25519 identities; signed approvals bound to exam/root/T; all 10 3-of-5 combos; 0-2 shares, duplicates, forgeries, reuse rejected |
| R12 | Valid centre credential required to decrypt | M1 | tests/security/test_package.py | **implemented** | Z_centre = X25519(e, centre_pub) in HKDF ikm; wrong/random credential fails; credential commitment checked at provisioning |
| R13 | No decryption before T even if all trustees and centres collude (declared assumptions) | M1 | tests/security/test_time_lock.py | **implemented** | all 5 shares + centre key without time_priv_T fail; time service refuses before T on its own clock (assumes honest, isolated time service + trusted provisioning) |
| R14 | Complete offline release payload <= 200 bytes | M1 | tests/release/test_offline.py | **pending** |  |
| R15 | Secure retrieval during connectivity failure | M1 | tests/release/test_offline.py | **pending** |  |
| R16 | Token components authenticated and bound to exam, centre and paper | M1 | tests/security/test_package.py | **implemented** | shares/time factor checked vs signed commitments; context in HKDF info + GCM AAD; wrong exam/paper/package tokens and 11 field mutations rejected |
| R17 | Verifiable assignment integrity (signed Merkle root, chain anchor) | M1 | tests/integrity/test_merkle.py | **pending** |  |
| R18 | Trustworthy accountability (hash-chained signed audit log) | M1 | tests/integrity/test_audit.py | **pending** |  |
| R19 | Investigate leaks containing 20-90 questions | M3 | tests/leak_intelligence/test_matching.py | **pending** |  |
| R20 | Partial and altered leaks with up to 10% word edits | M3 | tests/leak_intelligence/test_matching.py | **pending** |  |
| R21 | Fabricated items / up to 20% decoys | M3 | tests/leak_intelligence/test_decoys.py | **pending** |  |
| R22 | Setter-memory leaks | M3 | tests/leak_intelligence/test_attribution.py | **pending** |  |
| R23 | Mixed-source leaks from up to three papers | M3 | tests/leak_intelligence/test_attribution.py | **pending** |  |
| R24 | Evidence-based attribution with uncertainty reporting | M3 | tests/leak_intelligence/test_attribution.py | **pending** |  |
| R25 | Protected answer metadata separated from distributed paper data | M1 | tests/security/test_package.py | **implemented** | DistributedPaper schema has no answer/difficulty/setter; package contains only ciphertext + public commitments (checked) |
| R26 | Only established crypto libraries; AES-256-GCM, X25519, HKDF, Shamir 3-of-5, SHA-256, Ed25519 | M1 | tests/security/test_primitives.py | **implemented** | cryptography + PyCryptodome wrappers; low-order X25519, malformed signatures, bad tags rejected |
| R27 | Time release does not rely on a local clock check alone | M1 | tests/security/test_time_lock.py | **implemented** | decryption needs time_priv_T from separate service; centre clock +10y cannot unlock; no clock override surface |
| R28 | Dashboard and compliance report reflect every requirement | M1+M4 | tests/integration/test_compliance.py | **pending** |  |
<!-- MATRIX:END -->

## Test suites
| Path | Covers |
|---|---|
| tests/test_api_health.py | `/health`, schema endpoints, DB init + idempotent migrations |
| tests/test_schemas.py | fixtures validate (Pydantic + JSON Schema + round trip), generated files current, invariant rejections, no protected fields in distributable schemas |
| tests/test_token_codec.py | token byte layout 99 B / 132 B Base64 |
| tests/security/test_primitives.py | AES-GCM, X25519 (low-order rejection), HKDF, Ed25519 (forgery, domain separation), Shamir all 10 combos, sealing, strict Base64 |
| tests/security/test_package.py | D008 encrypt/decrypt, 10 combos, 0–2 shares, duplicates, corrupted/relabelled shares, wrong centre key, missing/wrong time factor, 11 manifest-field mutations, ciphertext tamper, untrusted signer, wrong exam/paper/package tokens, protected-metadata exclusion |
| tests/security/test_time_lock.py | early reveal refused, exact-T release, full collusion before T, centre clock +10 y, restart persistence, immutable release time, unauthorised registration, immutable storage, key substitution, outage fails closed, no clock override surface |
| tests/security/test_trustees.py | independent identities, quorum of distinct valid signatures, forged/reused approvals, conflicting statements, 10 combos through trustee release, approval-gated + coordinator-authenticated share release, wrong package/proof, deposit validation, no plaintext shares at rest |
| tests/test_requirements_traceability.py | per-requirement status + doc sync |
