"""GhostSelect: blind A/B/C selection (D013).

1. Allocation: 1,500 validated papers are shuffled with a CSPRNG; each centre
   gets 3 globally unique papers. For each centre the order (= labels A/B/C) is
   random and committed:  label_commitment = C("label-map", exam, centre, salt, A, B, C).
   A fallback seed is drawn and committed: C("fallback-seed", exam, seed).
   allocation_commitment covers every label commitment + the fallback commitment
   and is published/audited BEFORE any superintendent chooses.
2. Superintendent (authenticated by the centre's Ed25519 key) sees only the
   opaque labels and the commitments, and signs its choice.
3. No-shows at the deadline get  label = HMAC-SHA256(seed, exam|centre) mod 3;
   the seed is revealed afterwards so anyone can check the fallback.
Neither party alone controls the outcome: the mapping is fixed before the
choice, and the chooser cannot see what the labels hide. There is no
multi-party commit-reveal, hence no last-revealer withholding bias.
"""

from __future__ import annotations

import hashlib
import hmac

from backend.schemas.canonical import canonical_json
from backend.security.primitives import commit

LABELS = ("A", "B", "C")
SELECTION_LABEL = "blind-selection"


def label_commitment(exam_id: str, centre_id: str, salt: bytes, papers: tuple[str, str, str]) -> str:
    return commit("label-map", exam_id.encode(), centre_id.encode(), salt, *(p.encode() for p in papers))


def fallback_commitment(exam_id: str, seed: bytes) -> str:
    return commit("fallback-seed", exam_id.encode(), seed)


def allocation_commitment(exam_id: str, label_commitments: dict[str, str], fallback_commit: str) -> str:
    body = canonical_json({"exam_id": exam_id, "labels": dict(sorted(label_commitments.items())),
                           "fallback": fallback_commit})
    return hashlib.sha256(b"ghost-paper/v1/allocation\x00" + body).hexdigest()


def fallback_label(seed: bytes, exam_id: str, centre_id: str) -> str:
    digest = hmac.new(seed, f"{exam_id}|{centre_id}".encode(), hashlib.sha256).digest()
    return LABELS[int.from_bytes(digest, "big") % 3]


def selection_message(exam_id: str, centre_id: str, label: str, label_commit: str) -> bytes:
    return canonical_json({"exam_id": exam_id, "centre_id": centre_id, "label": label,
                           "label_commitment": label_commit})
