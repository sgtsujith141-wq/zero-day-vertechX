"""GhostLedger: deterministic, domain-separated SHA-256 Merkle tree.

leaf_hash = SHA-256(0x00 || domain("assignment-leaf") || canonical AssignmentLeaf)
node_hash = SHA-256(0x01 || left || right)
Odd node at a level is PROMOTED unchanged (no duplication, avoiding the
CVE-2012-2459 duplicate-leaf ambiguity). Leaves are sorted by centre_id.
Proof steps: "L:<hex>" sibling on the left, "R:<hex>" sibling on the right.
"""

from __future__ import annotations

import hashlib

from backend.schemas.canonical import canonical_json
from backend.schemas.models import AssignmentLeaf, AssignmentProof
from backend.security.primitives import CryptoError, ct_equal, domain


def leaf_hash(leaf: AssignmentLeaf) -> str:
    return hashlib.sha256(b"\x00" + domain("assignment-leaf") + canonical_json(leaf)).hexdigest()


def _node(left: str, right: str) -> str:
    return hashlib.sha256(b"\x01" + bytes.fromhex(left) + bytes.fromhex(right)).hexdigest()


class MerkleTree:
    def __init__(self, leaves: list[AssignmentLeaf]):
        if not leaves:
            raise ValueError("empty tree")
        ids = [l.centre_id for l in leaves]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate centre in assignment leaves")
        exams = {l.exam_id for l in leaves}
        if len(exams) != 1:
            raise ValueError("leaves span multiple exams")
        self.leaves = sorted(leaves, key=lambda l: l.centre_id)
        self.index = {l.centre_id: i for i, l in enumerate(self.leaves)}
        level = [leaf_hash(l) for l in self.leaves]
        self.levels: list[list[str]] = [level]
        while len(level) > 1:
            nxt = []
            for i in range(0, len(level), 2):
                nxt.append(_node(level[i], level[i + 1]) if i + 1 < len(level) else level[i])
            level = nxt
            self.levels.append(level)

    @property
    def root(self) -> str:
        return self.levels[-1][0]

    def proof(self, centre_id: str) -> AssignmentProof:
        idx = self.index[centre_id]
        steps: list[str] = []
        for level in self.levels[:-1]:
            sib = idx ^ 1
            if sib < len(level):
                steps.append(("L:" if sib < idx else "R:") + level[sib])
            idx //= 2
        leaf = self.leaves[self.index[centre_id]]
        return AssignmentProof(leaf=leaf, leaf_sha256=leaf_hash(leaf), proof=steps, merkle_root_sha256=self.root)


def compute_root(leaf: AssignmentLeaf, proof: list[str]) -> str:
    h = leaf_hash(leaf)
    for step in proof:
        side, _, sib = step.partition(":")
        if side not in ("L", "R") or len(sib) != 64:
            raise CryptoError("malformed proof step")
        try:
            bytes.fromhex(sib)
        except ValueError as exc:
            raise CryptoError("malformed proof step") from exc
        h = _node(sib, h) if side == "L" else _node(h, sib)
    return h


def verify_proof(proof: AssignmentProof, trusted_root: str) -> bool:
    """True iff the leaf hashes correctly and the path reproduces the TRUSTED root."""
    try:
        if not ct_equal(leaf_hash(proof.leaf), proof.leaf_sha256):
            return False
        return ct_equal(compute_root(proof.leaf, proof.proof), trusted_root)
    except CryptoError:
        return False
