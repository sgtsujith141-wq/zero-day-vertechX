"""Paper identifier and cryptographic fingerprint recognition.

Distinguishes claimed paper IDs, observed identifiers, question-id fingerprints,
and content-based similarity. Never treats a user-supplied identifier or hash as
verified without trusted paper material.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from backend.schemas.canonical import canonical_sha256
from backend.integrity.synthetic import paper_sha256 as m1_paper_sha256
from backend.schemas.models import Paper

_PAPER_ID_RE = re.compile(r"\b(P[0-9]{4})\b")
_SHA256_RE = re.compile(r"\b([0-9a-f]{64})\b", re.IGNORECASE)


@dataclass(frozen=True)
class FingerprintAssessment:
    claimed_paper_ids: tuple[str, ...]
    observed_hashes: tuple[str, ...]
    verified_paper_ids: tuple[str, ...]
    conflicting_claims: tuple[str, ...]
    notes: tuple[str, ...]


def assess_paper_fingerprints(
    raw_texts: Sequence[str],
    source_description: str,
    papers: Sequence[Paper],
    matched_question_ids: set[str],
) -> FingerprintAssessment:
    """Inspect claimed paper IDs/hashes and verify against trusted Paper objects."""
    corpus = " ".join([source_description, *raw_texts])
    claimed = tuple(sorted(set(_PAPER_ID_RE.findall(corpus))))
    observed_hashes = tuple(sorted({h.lower() for h in _SHA256_RE.findall(corpus)}))

    paper_map = {p.paper_id: p for p in papers}
    verified: list[str] = []
    conflicts: list[str] = []
    notes: list[str] = []

    # M1 uses comma-joined question IDs; legacy M3-generated papers use canonical JSON.
    for pid, paper in paper_map.items():
        computed_hashes = {
            canonical_sha256(paper.question_ids),
            m1_paper_sha256(paper.question_ids),
        }
        if paper.paper_sha256 in computed_hashes and paper.paper_sha256 in observed_hashes:
            verified.append(pid)

    # Check if claimed paper IDs conflict with matched content
    for pid in claimed:
        paper = paper_map.get(pid)
        if paper is None:
            conflicts.append(f"Claimed paper_id {pid} does not exist in candidate papers.")
            continue
        overlap = len(matched_question_ids & set(paper.question_ids))
        if matched_question_ids and overlap == 0:
            conflicts.append(
                f"Forged/conflicting paper_id claim {pid}: 0 matched questions belong to {pid}."
            )
        elif matched_question_ids and overlap < max(2, int(len(matched_question_ids) * 0.5)):
            conflicts.append(
                f"Weak/conflicting paper_id claim {pid}: only {overlap}/{len(matched_question_ids)} matched questions belong to {pid}."
            )

    if claimed and not verified:
        notes.append("Visible paper IDs were present but not authenticated.")
    if verified:
        notes.append(
            "Observed SHA-256 matched the paper's question_ids fingerprint only; "
            "no Ed25519 signature verification was performed."
        )

    return FingerprintAssessment(
        claimed_paper_ids=claimed,
        observed_hashes=observed_hashes,
        verified_paper_ids=tuple(sorted(set(verified))),
        conflicting_claims=tuple(conflicts),
        notes=tuple(notes),
    )
