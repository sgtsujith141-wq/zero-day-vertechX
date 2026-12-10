"""R17 (signed Merkle part): tamper detection on assignments, proofs, roots and signatures."""

import json
import sqlite3

import pytest

from backend.core.system import Conflict, verify_assignment_commitment
from backend.integrity.merkle import MerkleTree, compute_root, verify_proof
from backend.schemas.models import AssignmentCommitment, AssignmentLeaf, AssignmentProof, CentreAssignment
from backend.security.keystore import new_signing
from backend.security.primitives import CryptoError
from offline_client.edge import EdgeError, verify_bundle
from tests.harness import EXAM, build, to_state


def _leaf(i: int) -> AssignmentLeaf:
    return AssignmentLeaf(exam_id=EXAM, centre_id=f"C{i:03d}", paper_sha256=f"{i:064x}",
                          package_sha256=f"{i + 1000:064x}", release_at="2027-03-01T09:00:00Z")


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 7, 8, 9, 16, 17, 500])
def test_all_proofs_verify_for_odd_and_even_sizes(n):
    tree = MerkleTree([_leaf(i) for i in range(1, n + 1)])
    for i in range(1, n + 1):
        assert verify_proof(tree.proof(f"C{i:03d}"), tree.root)


def test_tree_rejects_duplicates_and_mixed_exams():
    with pytest.raises(ValueError):
        MerkleTree([_leaf(1), _leaf(1)])
    other = _leaf(2).model_copy(update={"exam_id": "EX-OTHER"})
    with pytest.raises(ValueError):
        MerkleTree([_leaf(1), other])


def test_invalid_proofs_and_roots_rejected():
    tree = MerkleTree([_leaf(i) for i in range(1, 10)])
    p = tree.proof("C004")
    # modified paper assignment in the leaf
    assert not verify_proof(p.model_copy(update={"leaf": p.leaf.model_copy(update={"paper_sha256": "f" * 64})}), tree.root)
    # modified ciphertext/package commitment
    assert not verify_proof(p.model_copy(update={"leaf": p.leaf.model_copy(update={"package_sha256": "e" * 64})}), tree.root)
    # swapped centre
    assert not verify_proof(p.model_copy(update={"leaf": p.leaf.model_copy(update={"centre_id": "C005"})}), tree.root)
    # tampered step, flipped orientation, truncated, malformed
    s0 = p.proof[0]
    flipped = ("R:" if s0.startswith("L:") else "L:") + s0[2:]
    for bad in ([("L:" + "0" * 64)] + p.proof[1:], [flipped] + p.proof[1:], p.proof[:-1], ["X:" + "0" * 64]):
        assert not verify_proof(p.model_copy(update={"proof": bad}), tree.root)
    # wrong root
    assert not verify_proof(p, "0" * 64)
    with pytest.raises(CryptoError):
        compute_root(p.leaf, ["L:zz"])


@pytest.fixture
def frozen(tmp_path):
    return to_state(build(tmp_path, 6, 2), "DISTRIBUTED")


def test_signed_root_and_signature_tamper(frozen):
    s = frozen.system
    c = s.assignment_commitment(EXAM)
    verify_assignment_commitment(c, s.authority.public)
    with pytest.raises(CryptoError):
        verify_assignment_commitment(c.model_copy(update={"merkle_root_sha256": "0" * 64}), s.authority.public)
    with pytest.raises(CryptoError):
        verify_assignment_commitment(c.model_copy(update={"num_assignments": 7}), s.authority.public)
    mallory = new_signing("m")
    with pytest.raises(CryptoError):
        verify_assignment_commitment(c, mallory.public)


def test_original_root_cannot_be_replaced(frozen):
    s = frozen.system
    with pytest.raises(sqlite3.DatabaseError):
        s.conn.execute("UPDATE assignment_roots SET json='{}'")
    with pytest.raises(sqlite3.DatabaseError):
        s.conn.execute("DELETE FROM assignment_roots")
    with pytest.raises(sqlite3.IntegrityError):
        s.conn.execute("INSERT INTO assignment_roots VALUES (?,?,?)", (EXAM, "{}", "x"))
    with pytest.raises(sqlite3.DatabaseError):
        s.conn.execute("UPDATE packages SET json='{}'")


def _rewrite_assignment(s, cid, **upd):
    ca = s._assignments(EXAM)[cid]
    s.conn.execute("UPDATE assignments SET json=? WHERE exam_id=? AND centre_id=?",
                   (CentreAssignment.model_validate({**ca.model_dump(mode="json"), **upd}).model_dump_json(), EXAM, cid))
    s.conn.commit()


def test_modified_assignment_detected(frozen):
    s = frozen.system
    assert s.verify_assignments(EXAM)["ok"]
    ca = s._assignments(EXAM)["C002"]
    other = next(p for p in ca.candidate_paper_ids if p != ca.selected_paper_id)
    _rewrite_assignment(s, "C002", selected_paper_id=other)
    v = s.verify_assignments(EXAM)
    assert not v["ok"] and v["recomputed_root"] != v["original_root"]
    with pytest.raises(Conflict):  # release refuses unverifiable assignment
        s.distribute(EXAM)


def test_swapped_assignments_detected(frozen):
    s = frozen.system
    a, b = s._assignments(EXAM)["C001"], s._assignments(EXAM)["C002"]
    _rewrite_assignment(s, "C001", candidate_paper_ids=b.candidate_paper_ids, selected_paper_id=b.selected_paper_id)
    _rewrite_assignment(s, "C002", candidate_paper_ids=a.candidate_paper_ids, selected_paper_id=a.selected_paper_id)
    assert not s.verify_assignments(EXAM)["ok"]
    incidents = s.conn.execute("SELECT COUNT(*) FROM incidents WHERE kind='assignment_integrity'").fetchone()[0]
    assert incidents >= 1


def test_offline_bundle_detects_tampering(frozen):
    good = json.loads(frozen.bundle_path("C003").read_text())
    verify_bundle(good)
    cases = {
        "root": lambda b: b["assignment_commitment"].__setitem__("merkle_root_sha256", "0" * 64),
        "proof": lambda b: b["assignment_proof"]["proof"].__setitem__(0, "L:" + "0" * 64),
        "leaf_paper": lambda b: b["assignment_proof"]["leaf"].__setitem__("paper_sha256", "1" * 64),
        "ciphertext": lambda b: b["package"].__setitem__("ciphertext_sha256", "2" * 64),
        "roster": lambda b: b["roster"][0].__setitem__("pin_scrypt_hex", "00"),
        "authority": lambda b: b["trust_anchors"].__setitem__("authority_public_b64", __import__("base64").b64encode(new_signing("m").public).decode()),
    }
    for name, mutate in cases.items():
        b = json.loads(json.dumps(good))
        mutate(b)
        with pytest.raises((EdgeError, Exception)):
            verify_bundle(b)
    other = json.loads(frozen.bundle_path("C004").read_text())
    swapped = dict(good, assignment_proof=other["assignment_proof"])
    with pytest.raises(EdgeError):
        verify_bundle(swapped)


def test_public_proof_verification_endpoint_logic(frozen):
    s = frozen.system
    p = s.proof(EXAM, "C005")
    assert s.verify_proof(EXAM, p)["valid"]
    bad = AssignmentProof.model_validate({**p.model_dump(mode="json"), "merkle_root_sha256": "0" * 64})
    assert s.verify_proof(EXAM, bad)["valid"]  # caller-supplied root is ignored; trusted root used
    bad2 = p.model_copy(update={"leaf": p.leaf.model_copy(update={"centre_id": "C006"})})
    assert not s.verify_proof(EXAM, bad2)["valid"]
