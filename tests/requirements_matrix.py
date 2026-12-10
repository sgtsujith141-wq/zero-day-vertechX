"""Machine-readable requirement matrix (single source). docs/TESTING.md's table is
rendered from this file:  python -m tests.render_matrix

status: "pending" | "partial" | "implemented". Only "implemented" requires the listed
test file to exist and pass. Skipped tests are never counted as passed.
Only the owner of a requirement changes its status (AGENTS.md).
"""

REQUIREMENTS: dict[str, dict[str, str]] = {
    "R01": {"text": "500 examination centres", "owner": "M1", "test": "tests/integration/test_simulation.py", "status": "implemented", "evidence": "500 centres generate own credentials and register; all 500 frozen, packaged and released in the full-scale simulation (synthetic papers)"},
    "R02": {"text": "100 centres offline at release", "owner": "M1", "test": "tests/integration/test_simulation.py", "status": "implemented", "evidence": "exactly 100 offline / 400 online; all 100 offline centres decrypt in a network-blocked subprocess with the time service stopped"},
    "R03": {"text": "3,000 questions across 10 topics", "owner": "M2", "test": "tests/paper_engine/test_bank.py", "status": "pending", "evidence": ""},
    "R04": {"text": "40 setters contribute exactly 75 questions each", "owner": "M2", "test": "tests/paper_engine/test_bank.py", "status": "pending", "evidence": ""},
    "R05": {"text": "90 unique questions per paper, exactly 9 per topic, 1 mark each", "owner": "M2", "test": "tests/paper_engine/test_generation.py", "status": "pending", "evidence": ""},
    "R06": {"text": "At most 6 questions from any setter per paper", "owner": "M2", "test": "tests/paper_engine/test_generation.py", "status": "pending", "evidence": ""},
    "R07": {"text": "Papers are distinct", "owner": "M2", "test": "tests/paper_engine/test_generation.py", "status": "pending", "evidence": ""},
    "R08": {"text": "Rasch expected-score spread <= 0.5 at abilities -1, 0, +1", "owner": "M2", "test": "tests/paper_engine/test_fairness.py", "status": "pending", "evidence": ""},
    "R09": {"text": "Difficulty-balanced papers with controlled setter exposure and overlap", "owner": "M2", "test": "tests/paper_engine/test_fairness.py", "status": "pending", "evidence": ""},
    "R10": {"text": "1,500 candidates (3/centre), blind selection, 500 frozen before distribution; unselected never exposed", "owner": "M1", "test": "tests/integrity/test_selection.py", "status": "implemented", "evidence": "1,500 globally unique candidates (DB-enforced), 3/centre, signed blind A/B/C choice or pre-committed fallback, 500 frozen; unselected never packaged; full scale in tests/integration/test_simulation.py"},
    "R11": {"text": "Five independent trustees; at least three approvals required", "owner": "M1", "test": "tests/security/test_trustees.py", "status": "implemented", "evidence": "5 independent Ed25519 identities; signed approvals bound to exam/root/T; all 10 3-of-5 combos; 0-2 shares, duplicates, forgeries, reuse rejected"},
    "R12": {"text": "Valid centre credential required to decrypt", "owner": "M1", "test": "tests/security/test_package.py", "status": "implemented", "evidence": "Z_centre = X25519(e, centre_pub) in HKDF ikm; wrong/random credential fails; credential commitment checked at provisioning; online release also requires an Ed25519-signed, nonce-fresh centre request (tests/release/test_online.py)"},
    "R13": {"text": "No decryption before T even if all trustees and centres collude (declared assumptions)", "owner": "M1", "test": "tests/security/test_time_lock.py", "status": "implemented", "evidence": "all 5 shares + centre key without time_priv_T fail; time service refuses before T on its own clock (assumes honest, isolated time service + trusted provisioning)"},
    "R14": {"text": "Complete offline release payload <= 200 bytes", "owner": "M1", "test": "tests/release/test_offline.py", "status": "implemented", "evidence": "measured real tokens: 99 B raw, 132 B Base64 (max transmitted 132 <= 200; fits one 160-char SMS); every single-byte modification rejected"},
    "R15": {"text": "Secure retrieval during connectivity failure", "owner": "M1", "test": "tests/release/test_offline.py", "status": "implemented", "evidence": "offline client verifies bundle + token and decrypts with sockets blocked; no backend/chain/time service needed; local server keeps sessions through connectivity loss and syncs audit after reconnection"},
    "R16": {"text": "Token components authenticated and bound to exam, centre and paper", "owner": "M1", "test": "tests/security/test_package.py", "status": "implemented", "evidence": "shares/time factor checked vs signed commitments; context in HKDF info + GCM AAD; wrong exam/paper/package tokens and 11 field mutations rejected"},
    "R17": {"text": "Verifiable assignment integrity (signed Merkle root, chain anchor)", "owner": "M1", "test": "tests/integrity/test_merkle.py", "status": "pending", "evidence": ""},
    "R18": {"text": "Trustworthy accountability (hash-chained signed audit log)", "owner": "M1", "test": "tests/integrity/test_audit.py", "status": "pending", "evidence": ""},
    "R19": {"text": "Investigate leaks containing 20-90 questions", "owner": "M3", "test": "tests/leak_intelligence/test_matching.py", "status": "pending", "evidence": ""},
    "R20": {"text": "Partial and altered leaks with up to 10% word edits", "owner": "M3", "test": "tests/leak_intelligence/test_matching.py", "status": "pending", "evidence": ""},
    "R21": {"text": "Fabricated items / up to 20% decoys", "owner": "M3", "test": "tests/leak_intelligence/test_decoys.py", "status": "pending", "evidence": ""},
    "R22": {"text": "Setter-memory leaks", "owner": "M3", "test": "tests/leak_intelligence/test_attribution.py", "status": "pending", "evidence": ""},
    "R23": {"text": "Mixed-source leaks from up to three papers", "owner": "M3", "test": "tests/leak_intelligence/test_attribution.py", "status": "pending", "evidence": ""},
    "R24": {"text": "Evidence-based attribution with uncertainty reporting", "owner": "M3", "test": "tests/leak_intelligence/test_attribution.py", "status": "pending", "evidence": ""},
    "R25": {"text": "Protected answer metadata separated from distributed paper data", "owner": "M1", "test": "tests/security/test_package.py", "status": "implemented", "evidence": "DistributedPaper schema has no answer/difficulty/setter; package contains only ciphertext + public commitments (checked)"},
    "R26": {"text": "Only established crypto libraries; AES-256-GCM, X25519, HKDF, Shamir 3-of-5, SHA-256, Ed25519", "owner": "M1", "test": "tests/security/test_primitives.py", "status": "implemented", "evidence": "cryptography + PyCryptodome wrappers; low-order X25519, malformed signatures, bad tags rejected"},
    "R27": {"text": "Time release does not rely on a local clock check alone", "owner": "M1", "test": "tests/security/test_time_lock.py", "status": "implemented", "evidence": "decryption needs time_priv_T from separate service; centre clock +10y cannot unlock; no clock override surface"},
    "R28": {"text": "Dashboard and compliance report reflect every requirement", "owner": "M1+M4", "test": "tests/integration/test_compliance.py", "status": "pending", "evidence": ""},
}
