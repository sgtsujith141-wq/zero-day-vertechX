"""Synthetic question bank (R03, R04): 3,000 template-generated CS MCQs, 10 topics x 300,
40 topic-specialist setters x 75, Rasch difficulty b in [-4, 4].

Difficulty is a PROTOTYPE ESTIMATE: questions are ranked by a template complexity
heuristic within each topic and mapped to nine strata (-2 .. +2 logits) plus a small
seeded jitter. It is not calibrated on real candidate responses.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import Counter
from pathlib import Path
from typing import Iterable, Sequence

from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import OptionLabel, ProtectedQuestionMetadata, Question, QuestionContent, QuestionOption

from .config import (
    DEFAULT_SEED,
    DIFFICULTY_JITTER,
    NUM_QUESTIONS,
    NUM_SETTERS,
    NUM_TOPICS,
    QUESTIONS_PER_SETTER,
    QUESTIONS_PER_TOPIC,
    SETTERS_PER_TOPIC,
    STRATA_CENTRES,
    TOPICS,
)
from .templates import TOPIC_GENERATORS

LABELS = [OptionLabel.A, OptionLabel.B, OptionLabel.C, OptionLabel.D]


def _fallback(correct: str) -> list[str]:
    m = re.fullmatch(r"-?\d+(\.(\d+))?", correct)
    if not m:
        return []
    nd = len(m.group(2) or "")
    v = float(correct)
    if nd == 0:
        return [str(int(v) + k) for k in (1, -1, 2, -2, 3, 5, 10)]
    # Decimal answers: plausible scaled mistakes, never near-duplicates like 90.000 vs 90.001.
    return [f"{v * k:.{nd}f}" for k in (1.25, 0.8, 1.5, 0.5, 2.0, 0.25)] + [f"{v + k:.{nd}f}" for k in (1, 2, 5)]


def _finalise(correct: str, distractors: Iterable[str]) -> list[str] | None:
    out: list[str] = []
    for d in list(distractors) + _fallback(correct):
        d = str(d)
        if d.strip() and d != correct and d not in out:
            out.append(d)
        if len(out) == 3:
            return out
    return None


def _strata_sizes(n: int, k: int = len(STRATA_CENTRES)) -> list[int]:
    base, extra = divmod(n, k)
    return [base + (1 if i < extra else 0) for i in range(k)]


def build_bank(seed: int = DEFAULT_SEED) -> list[Question]:
    """Deterministically build the full 3,000-question bank."""
    rng = random.Random(f"ghostforge-bank-{seed}")
    seen: set[str] = set()
    bank: list[Question] = []
    for t_idx, topic in enumerate(sorted(TOPICS)):
        gens = TOPIC_GENERATORS[topic]
        items: list[tuple[str, str, list[str], float]] = []
        attempts = 0
        while len(items) < QUESTIONS_PER_TOPIC:
            attempts += 1
            if attempts > 200_000:
                raise RuntimeError(f"template space exhausted for {topic}")
            stem, correct, dist, cx = rng.choice(gens)(rng)
            if stem in seen:
                continue
            fin = _finalise(correct, dist)
            if fin is None:
                continue
            seen.add(stem)
            items.append((stem, correct, fin, float(cx)))

        # Rank by complexity -> nine strata -> difficulty b.
        ranked = sorted(range(len(items)), key=lambda i: (items[i][3], rng.random()))
        diff: dict[int, float] = {}
        setter: dict[int, int] = {}
        pos = 0
        for s, size in enumerate(_strata_sizes(len(items))):
            for i in ranked[pos:pos + size]:
                diff[i] = round(STRATA_CENTRES[s] + rng.uniform(-DIFFICULTY_JITTER, DIFFICULTY_JITTER), 4)
            pos += size
        for k, i in enumerate(ranked):  # each setter spans all strata of the topic
            setter[i] = t_idx * SETTERS_PER_TOPIC + k % SETTERS_PER_TOPIC + 1

        # Shuffle ID assignment so IDs reveal neither difficulty nor setter.
        order = list(range(len(items)))
        rng.shuffle(order)
        for pos_in_topic, i in enumerate(order):
            stem, correct, dist, _ = items[i]
            qid = f"Q{t_idx * QUESTIONS_PER_TOPIC + pos_in_topic + 1:04d}"
            texts = [correct] + dist
            rng.shuffle(texts)
            options = [QuestionOption(label=LABELS[j], text=texts[j]) for j in range(4)]
            content = QuestionContent(question_id=qid, topic_id=topic, stem=stem, options=options)
            prot = ProtectedQuestionMetadata(
                question_id=qid,
                setter_id=f"S{setter[i]:02d}",
                correct_option=LABELS[texts.index(correct)],
                difficulty=diff[i],
                content_sha256=canonical_sha256(content),
            )
            bank.append(Question(content=content, protected=prot))
    bank.sort(key=lambda q: q.content.question_id)
    return bank


def validate_bank(bank: Sequence[Question]) -> list[str]:
    """Independent structural/semantic checks. Returns a list of error strings (empty = valid)."""
    errs: list[str] = []
    if len(bank) != NUM_QUESTIONS:
        errs.append(f"expected {NUM_QUESTIONS} questions, got {len(bank)}")
    ids = [q.content.question_id for q in bank]
    if len(set(ids)) != len(ids):
        errs.append("duplicate question ids")
    expected_ids = {f"Q{i:04d}" for i in range(1, NUM_QUESTIONS + 1)}
    if set(ids) != expected_ids:
        errs.append("question ids are not exactly Q0001..Q3000")
    topics = Counter(q.content.topic_id for q in bank)
    if len(topics) != NUM_TOPICS or any(c != QUESTIONS_PER_TOPIC for c in topics.values()):
        errs.append(f"topic distribution invalid: {dict(topics)}")
    setters = Counter(q.protected.setter_id for q in bank)
    if len(setters) != NUM_SETTERS or any(c != QUESTIONS_PER_SETTER for c in setters.values()):
        errs.append(f"setter distribution invalid: {dict(setters)}")
    stems = [q.content.stem.strip().lower() for q in bank]
    if len(set(stems)) != len(stems):
        errs.append("duplicate question stems")
    for q in bank:
        qid = q.content.question_id
        b = q.protected.difficulty
        if not (math.isfinite(b) and -4.0 <= b <= 4.0):
            errs.append(f"{qid}: difficulty out of range")
        texts = [o.text for o in q.content.options]
        if len(set(texts)) != 4:
            errs.append(f"{qid}: options not distinct")
        if q.protected.correct_option not in {o.label for o in q.content.options}:
            errs.append(f"{qid}: correct option missing")
        if canonical_sha256(q.content) != q.protected.content_sha256:
            errs.append(f"{qid}: content_sha256 mismatch")
    return errs


def save_bank(bank: Sequence[Question], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([q.model_dump(mode="json") for q in bank], ensure_ascii=False), encoding="utf-8")


def load_bank(path: Path) -> list[Question]:
    """Import a bank in shared `Question` JSON format (also used for authorised external imports)."""
    return [Question.model_validate(x) for x in json.loads(Path(path).read_text(encoding="utf-8"))]
