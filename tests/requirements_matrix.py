"""Machine-readable requirement list. Mirrors docs/TESTING.md (kept in sync by a test).

status: "pending" until an end-to-end test in the listed file passes.
Only the owner of a requirement flips it to "implemented" (see docs/HANDOFF.md).
"""

REQUIREMENTS: dict[str, dict[str, str]] = {
    "R01": {"text": "500 examination centres", "owner": "M1", "test": "tests/integration/test_scale.py", "status": "pending"},
    "R02": {"text": "100 centres offline at release", "owner": "M1", "test": "tests/release/test_offline_release.py", "status": "pending"},
    "R03": {"text": "3,000 questions across 10 topics", "owner": "M2", "test": "tests/paper_engine/test_bank.py", "status": "pending"},
    "R04": {"text": "40 setters contribute exactly 75 questions each", "owner": "M2", "test": "tests/paper_engine/test_bank.py", "status": "pending"},
    "R05": {"text": "90 unique questions per paper, exactly 9 per topic, 1 mark each", "owner": "M2", "test": "tests/paper_engine/test_generation.py", "status": "pending"},
    "R06": {"text": "At most 6 questions from any setter per paper", "owner": "M2", "test": "tests/paper_engine/test_generation.py", "status": "pending"},
    "R07": {"text": "Papers are distinct", "owner": "M2", "test": "tests/paper_engine/test_generation.py", "status": "pending"},
    "R08": {"text": "Rasch expected-score spread <= 0.5 at abilities -1, 0, +1", "owner": "M2", "test": "tests/paper_engine/test_fairness.py", "status": "pending"},
    "R09": {"text": "Difficulty-balanced papers with controlled setter exposure and overlap", "owner": "M2", "test": "tests/paper_engine/test_fairness.py", "status": "pending"},
    "R10": {"text": "1,500 candidates (3/centre), blind selection, 500 frozen before distribution; unselected never exposed", "owner": "M1", "test": "tests/integrity/test_selection.py", "status": "pending"},
    "R11": {"text": "Five independent trustees; at least three approvals required", "owner": "M1", "test": "tests/security/test_trustees.py", "status": "pending"},
    "R12": {"text": "Valid centre credential required to decrypt", "owner": "M1", "test": "tests/security/test_centre_credential.py", "status": "pending"},
    "R13": {"text": "No decryption before T even if all trustees and centres collude (declared assumptions)", "owner": "M1", "test": "tests/security/test_time_lock.py", "status": "pending"},
    "R14": {"text": "Complete offline release payload <= 200 bytes", "owner": "M1", "test": "tests/release/test_offline_release.py", "status": "pending"},
    "R15": {"text": "Secure retrieval during connectivity failure", "owner": "M1", "test": "tests/release/test_offline_release.py", "status": "pending"},
    "R16": {"text": "Token components authenticated and bound to exam, centre and paper", "owner": "M1", "test": "tests/security/test_token_binding.py", "status": "pending"},
    "R17": {"text": "Verifiable assignment integrity (signed Merkle root, chain anchor)", "owner": "M1", "test": "tests/integrity/test_merkle.py", "status": "pending"},
    "R18": {"text": "Trustworthy accountability (hash-chained signed audit log)", "owner": "M1", "test": "tests/integrity/test_audit_chain.py", "status": "pending"},
    "R19": {"text": "Investigate leaks containing 20-90 questions", "owner": "M3", "test": "tests/leak_intelligence/test_matching.py", "status": "pending"},
    "R20": {"text": "Partial and altered leaks with up to 10% word edits", "owner": "M3", "test": "tests/leak_intelligence/test_matching.py", "status": "pending"},
    "R21": {"text": "Fabricated items / up to 20% decoys", "owner": "M3", "test": "tests/leak_intelligence/test_decoys.py", "status": "pending"},
    "R22": {"text": "Setter-memory leaks", "owner": "M3", "test": "tests/leak_intelligence/test_attribution.py", "status": "pending"},
    "R23": {"text": "Mixed-source leaks from up to three papers", "owner": "M3", "test": "tests/leak_intelligence/test_attribution.py", "status": "pending"},
    "R24": {"text": "Evidence-based attribution with uncertainty reporting", "owner": "M3", "test": "tests/leak_intelligence/test_attribution.py", "status": "pending"},
    "R25": {"text": "Protected answer metadata separated from distributed paper data", "owner": "M1", "test": "tests/security/test_package_contents.py", "status": "pending"},
    "R26": {"text": "Only established crypto libraries; AES-256-GCM, X25519, HKDF, Shamir 3-of-5, SHA-256, Ed25519", "owner": "M1", "test": "tests/security/test_primitives.py", "status": "pending"},
    "R27": {"text": "Time release does not rely on a local clock check alone", "owner": "M1", "test": "tests/security/test_time_lock.py", "status": "pending"},
    "R28": {"text": "Dashboard and compliance report reflect every requirement", "owner": "M1+M4", "test": "tests/integration/test_compliance.py", "status": "pending"},
}
