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
| R01 | 500 examination centres | M1 | tests/integration/test_simulation.py | **implemented** | 500 centres generate own credentials and register; all 500 frozen, packaged and released in the full-scale simulation (synthetic papers) |
| R02 | 100 centres offline at release | M1 | tests/integration/test_simulation.py | **implemented** | exactly 100 offline / 400 online; all 100 offline centres decrypt in a network-blocked subprocess with the time service stopped |
| R03 | 3,000 questions across 10 topics | M2 | tests/paper_engine/test_bank.py | **implemented** | M2 GhostForge build_bank(seed): 3,000 questions Q0001-Q3000, 10 topics x 300; validate_bank()==[]; test_r03 passed on merged m1/phase5-integration (2026-12-10); M1 gate accepted the same bank via live HTTP ingest (docs/evidence_ghostforge_http_ingest.json) |
| R04 | 40 setters contribute exactly 75 questions each | M2 | tests/paper_engine/test_bank.py | **implemented** | S01-S40 each exactly 75 questions (test_r04, passed on merged branch); setter exposure 3366-3382 vs expected 3375 in real export |
| R05 | 90 unique questions per paper, exactly 9 per topic, 1 mark each | M2 | tests/paper_engine/test_generation.py | **implemented** | 1,500 papers x 90 unique questions, exactly 9 per topic, checked for every paper (test_r05_r06_r07_full_scale, passed); M1 ingest gate independently re-validated all 1,500 (HTTP 200) |
| R06 | At most 6 questions from any setter per paper | M2 | tests/paper_engine/test_generation.py | **implemented** | max setter questions in any paper = 6 across all 1,500 (test_r05_r06_r07_full_scale; export max_in_any_paper=6); M1 gate re-checks |
| R07 | Papers are distinct | M2 | tests/paper_engine/test_generation.py | **implemented** | 1,500 distinct question combinations (test_r05_r06_r07_full_scale); M1 ingest DB uniqueness + gate accepted |
| R08 | Rasch expected-score spread <= 0.5 at abilities -1, 0, +1 | M2 | tests/paper_engine/test_fairness.py | **implemented** | Rasch spreads 0.3989/0.3988/0.3987 at theta -1/0/+1 over all 1,500 (pure-Python recomputation in test_r08; verifier rejects an unfair paper); M1 gate independently recomputed the same spreads over HTTP; selected 500 also <=0.5 (0.3982/0.3938/0.3960) |
| R09 | Difficulty-balanced papers with controlled setter exposure and overlap | M2 | tests/paper_engine/test_fairness.py | **implemented** | 9 difficulty strata per topic per paper; question reuse 44-46 (target 45, 0 unused); setter exposure within 5%; 500 proposed groups with ZERO within-group overlap, preserved by M1 allocator (mode=precomputed_groups, max_overlap=0, D036/D040) |
| R10 | 1,500 candidates (3/centre), blind selection, 500 frozen before distribution; unselected never exposed | M1 | tests/integrity/test_selection.py | **implemented** | 1,500 globally unique candidates (DB-enforced), 3/centre, signed blind A/B/C choice or pre-committed fallback, 500 frozen; unselected never packaged; full scale in tests/integration/test_simulation.py |
| R11 | Five independent trustees; at least three approvals required | M1 | tests/security/test_trustees.py | **implemented** | 5 independent Ed25519 identities; signed approvals bound to exam/root/T; all 10 3-of-5 combos; 0-2 shares, duplicates, forgeries, reuse rejected |
| R12 | Valid centre credential required to decrypt | M1 | tests/security/test_package.py | **implemented** | Z_centre = X25519(e, centre_pub) in HKDF ikm; wrong/random credential fails; credential commitment checked at provisioning; online release also requires an Ed25519-signed, nonce-fresh centre request (tests/release/test_online.py) |
| R13 | No decryption before T even if all trustees and centres collude (declared assumptions) | M1 | tests/security/test_time_lock.py | **implemented** | all 5 shares + centre key without time_priv_T fail; time service refuses before T on its own clock (assumes honest, isolated time service + trusted provisioning) |
| R14 | Complete offline release payload <= 200 bytes | M1 | tests/release/test_offline.py | **implemented** | measured real tokens: 99 B raw, 132 B Base64 (max transmitted 132 <= 200; fits one 160-char SMS); every single-byte modification rejected |
| R15 | Secure retrieval during connectivity failure | M1 | tests/release/test_offline.py | **implemented** | offline client verifies bundle + token and decrypts with sockets blocked; no backend/chain/time service needed; local server keeps sessions through connectivity loss and syncs audit after reconnection |
| R16 | Token components authenticated and bound to exam, centre and paper | M1 | tests/security/test_package.py | **implemented** | shares/time factor checked vs signed commitments; context in HKDF info + GCM AAD; wrong exam/paper/package tokens and 11 field mutations rejected |
| R17 | Verifiable assignment integrity (signed Merkle root, chain anchor) | M1 | tests/integrity/test_chain.py | **implemented** | signed Merkle root (immutable, tamper tests in tests/integrity/test_merkle.py) + GhostLedger.sol on a real Hardhat node: anchored root verified on-chain, NotAnchor/AlreadyAnchored reverts for unauthorized/replacement, release unaffected by chain outage. Chain tests SKIP (not pass) without blockchain/node_modules |
| R18 | Trustworthy accountability (hash-chained signed audit log) | M1 | tests/integrity/test_audit.py | **implemented** | Ed25519-signed hash chains per actor; modification/reorder/insert/forgery detected; truncation and signer rewrite detected only against retained checkpoints (local + on-chain); idempotent sync, gaps rejected, forks recorded; append-only store; no secrets in events |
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
| tests/release/test_online.py, test_offline.py | online gates, idempotency, replay, every single-byte token mutation, channel flags, socket-blocked offline decryption |
| tests/release/test_local_server.py | operator-token gating, sessions, safe shuffling, no-store, restart recovery, audit sync after reconnection |
| tests/integrity/test_selection.py, test_merkle.py | blind A/B/C + fallback, allocation uniqueness, signed immutable root, proofs, tamper detection |
| tests/integrity/test_chain.py | real Hardhat node: anchoring, NotAnchor/NotOwner/AlreadyAnchored reverts, outage tolerance (skips without node_modules) |
| tests/integrity/test_audit.py | modification/reorder/removal/forgery, truncation + rewrite vs checkpoints, idempotent sync, gaps, forks, append-only |
| tests/integration/test_api_flow.py, test_compliance.py | lifecycle over HTTP with roles; compliance statuses from live data |
| tests/integration/test_simulation.py (`slow`) | 500 centres, 400 online / 100 offline, real time-service process |
| tests/forensics/test_release_evidence.py | issuance ≠ decryption; real local-server events confirm; forged (ingest + raw DB), wrong paper/package/token/centre rejected; offline pending until sync; duplicates; legacy events |
| tests/forensics/test_audit_snapshot.py | full-chain verification before exam filtering; invalid/unverified/gap/truncation; conflicts; pending sync; blockchain unavailable ≠ tampering; read-only handle; stable snapshot reference |
| tests/forensics/test_vault.py | AES-GCM roundtrip, ciphertext tamper, swapped ciphertext (wrong context), cross-exam = not found, roles, path traversal, immutability, no plaintext/key on disk or in DB |
| tests/forensics/test_pdf_intake.py | text PDF, scanned → ocr_required, encrypted, malformed, non-PDF, oversized, page/text limits, timeout, JS/actions not executed, sandbox blocks network/subprocess/writes |
| tests/forensics/test_incidents.py, test_integration.py, test_forensic_api.py | idempotent append-only incidents, advice-only recommendations, human-only reviews; factory unavailable via substitution → 501; protocol-violating factory rejected; real GhostTrace over HTTP when merged (SKIPPED until M3 merges); adapter modes with a test double (not GhostTrace); pre-release restriction + grants; evidence upload limits |
| tests/security/test_secure_files.py | every generated secret owner-only (POSIX 0600 / Windows ACL), atomic + exclusive writes, fail-closed when protection impossible, Windows icacls parsing. On a platform where ACLs cannot be verified the check is SKIPPED as UNSUPPORTED, never passed (D038) |
| tests/integration/test_simulation_timing.py (`slow`) | D037: with a 1 s lead the report is either an executed + blocked pre-T probe or explicitly "not tested" (never an unearned pass); a 30 s lead always runs the probe; time lock holds either way. A guaranteed overrun cannot be forced, because the time service refuses T <= now |
| tests/paper_engine/test_backend_integration.py (M1 takeover) | GhostForge full-scale output over the authenticated HTTP API (in-process): 401/403, malformed paper, missing/incomplete/duplicate/unknown groups rejected with nothing persisted; 3000/1500/1/1500 rows after reopen, GENERATED; allocation keeps all 500 groups intact (overlap 0), randomised; blind view content-free; signed superintendent choices; freeze + signed root verify; 500 unique selected papers inside their groups, recomputed spread ≤ 0.5; analytics content-free and R03–R09 pass; papers:generate 501 without GhostForge, 401 without auth, real bank/verifier/gate |
| tests/paper_engine/* (M2) | R03–R09 at full scale (1,500 papers, ~2 min setup), independent Rasch recomputation, answer-free render, M1 gate, isolated SQLite ingest/allocate/select |
| tests/integrity/test_candidate_groups.py | D036 groups preserved as units, centre/label randomisation, invalid groups rejected before persistence, immutability, overlap metrics, full-size live HTTP ingestion (`slow`) |
| tests/forensics/test_ghostbrain_api.py | D047 over the REAL ProductionGhostBrainService: 401/403 for every route and role; full workflow (upload → incident → correlate → timeline/assessments/hypotheses/recommendations → review) with persistence; replay adds no entries; review idempotency; admin redaction with no question content; body substitution/identity fields rejected; unknown, other-leak, non-LeakSubmission, foreign-exam-claim, cross-exam and derived evidence rejected; pre-release 403 without a grant or with another incident's grant, 200 with this incident's grant; security events take identity from auth only (forged provenance/source/exam rejected; out-of-scope category 403); 501/503 fail-closed; non-production service refused |
| tests/forensics/test_response_auth.py | D044 against M3's real gateway: signed approval passes once (replay rejected); wrong key, tampered target, unknown approver, role mismatch, expired, future, over-long and garbage proofs rejected; CallerContext only for authenticated roles; trustee keys registered; signed assignment verification in ForensicInputs |
| tests/forensics/test_pdf_intake.py (D043 cases) | real worker with `resource` unavailable: fails closed by default; explicit opt-in flagged `os_limits_unavailable`; POSIX reports applied limits |
| tests/test_requirements_traceability.py | per-requirement status + doc sync |
