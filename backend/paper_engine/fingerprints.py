"""Paper fingerprints.

* paper_sha256 (order-SENSITIVE): SHA-256 of the comma-joined ordered question ids, UTF-8.
  This matches backend/schemas/examples.py (fixture) and, per the team, M1's
  backend.integrity.synthetic.paper_sha256 at 68bd00c. Not JSON-encoded.
* combination_sha256 (order-INDEPENDENT): SHA-256 of comma-joined SORTED ids. Used only
  for distinctness / forensic membership identity; never stored on the shared Paper model.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Iterable, Sequence

from backend.schemas.models import Paper


def paper_sha256(question_ids: Sequence[str]) -> str:
    return hashlib.sha256(",".join(question_ids).encode("utf-8")).hexdigest()


def combination_key(question_ids: Iterable[str]) -> frozenset[str]:
    return frozenset(question_ids)


def combination_sha256(question_ids: Iterable[str]) -> str:
    return hashlib.sha256(",".join(sorted(question_ids)).encode("utf-8")).hexdigest()


def membership_index(papers: Sequence[Paper]) -> dict[str, list[str]]:
    """question_id -> sorted list of paper_ids containing it (CENTRAL-ONLY forensic data)."""
    idx: dict[str, list[str]] = defaultdict(list)
    for p in papers:
        for q in p.question_ids:
            idx[q].append(p.paper_id)
    return {q: sorted(v) for q, v in sorted(idx.items())}
