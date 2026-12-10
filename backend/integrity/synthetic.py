"""SYNTHETIC FIXTURE ADAPTER — not Member 2's paper engine.

Produces a valid 3,000-question bank and 1,500 candidate papers so the M1
security pipeline can be exercised end to end before GhostForge (M2) lands.

Construction (deliberately trivial, NOT an optimiser):
  * question q (0..2999): topic T(q % 10 + 1), setter S(q // 75 + 1)
  * within each topic, questions are split into 9 difficulty strata with
    IDENTICAL difficulty per stratum, so every paper (one item per stratum per
    topic) has the same difficulty multiset; the Rasch spread is therefore 0
    by construction, not by optimisation.
Everything is marked generator_version="SYNTHETIC-FIXTURE". Results obtained
with it never count toward M2 requirements R03–R09.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict

from backend.schemas.canonical import canonical_sha256, sha256_hex
from backend.schemas.models import (
    OptionLabel,
    Paper,
    ProtectedQuestionMetadata,
    Question,
    QuestionContent,
    QuestionOption,
)

GENERATOR_VERSION = "SYNTHETIC-FIXTURE"
STRATA = 9
STRATUM_DIFFICULTY = [-2.0 + 0.5 * k for k in range(STRATA)]


def paper_sha256(question_ids: list[str]) -> str:
    """Paper commitment: SHA-256 of comma-joined ordered question ids (contract definition)."""
    return sha256_hex(",".join(question_ids).encode())


def synthetic_bank(seed: int = 7) -> list[Question]:
    rng = random.Random(seed)
    bank = []
    for q in range(3000):
        topic = q % 10
        j = q // 10
        stratum = j % STRATA
        opts = [QuestionOption(label=l, text=f"[SYNTHETIC] option {l.value} of Q{q + 1:04d}") for l in OptionLabel]
        if q % 50 == 0:  # some order-dependent options to exercise safe shuffling
            opts[3] = QuestionOption(label=OptionLabel.D, text="All of the above")
        content = QuestionContent(
            question_id=f"Q{q + 1:04d}", topic_id=f"T{topic + 1:02d}",
            stem=f"[SYNTHETIC] Topic {topic + 1} item {j} (stratum {stratum}). Placeholder stem {q + 1}?",
            options=opts)
        bank.append(Question(content=content, protected=ProtectedQuestionMetadata(
            question_id=content.question_id, setter_id=f"S{q // 75 + 1:02d}",
            correct_option=list(OptionLabel)[rng.randrange(4)], difficulty=STRATUM_DIFFICULTY[stratum],
            content_sha256=canonical_sha256(content))))
    return bank


def synthetic_papers(bank: list[Question], exam_id: str, count: int = 1500, seed: int = 11) -> list[Paper]:
    rng = random.Random(seed)
    pools: dict[tuple[str, int], list[Question]] = defaultdict(list)
    for q in bank:
        stratum = STRATUM_DIFFICULTY.index(q.protected.difficulty)
        pools[(q.content.topic_id, stratum)].append(q)
    papers, seen = [], set()
    while len(papers) < count:
        setters: Counter = Counter()
        chosen: list[Question] = []
        ok = True
        for topic in sorted({t for t, _ in pools}):
            for k in range(STRATA):
                cands = [q for q in pools[(topic, k)] if setters[q.protected.setter_id] < 6]
                if not cands:
                    ok = False
                    break
                q = rng.choice(cands)
                setters[q.protected.setter_id] += 1
                chosen.append(q)
            if not ok:
                break
        if not ok:
            continue
        qids = [q.content.question_id for q in chosen]
        key = frozenset(qids)
        if key in seen:
            continue
        seen.add(key)
        papers.append(Paper(
            paper_id=f"P{len(papers) + 1:04d}", exam_id=exam_id, question_ids=qids,
            topic_counts=dict(Counter(q.content.topic_id for q in chosen)), setter_counts=dict(setters),
            generator_version=GENERATOR_VERSION, generation_seed=seed, paper_sha256=paper_sha256(qids)))
    return papers
