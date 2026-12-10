"""Question extraction, normalization, and semantic-flip detection.

Preserves mathematical operators, numeric values, negations, and technical
identifiers while stripping harmless numbering/formatting differences.
"""

from __future__ import annotations

from collections import Counter

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from typing import Sequence

from backend.schemas.models import QuestionContent

_QUESTION_SPLIT_RE = re.compile(
    r"(?m)^(?:\s*(?:Q(?:uestion)?\s*\.?\s*)?\d{1,3}\s*[\.\):\-])\s+"
)
_LEADING_NUM_RE = re.compile(
    r"^\s*(?:Q(?:uestion)?\s*\.?\s*\d{1,3}|\(\d{1,3}\)|\d{1,3})\s*[\.\):\-]?\s*",
    re.IGNORECASE,
)
_OPTION_PREFIX_RE = re.compile(r"(?m)^\s*\(?([A-Da-d])\)?[\.\):]\s+")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+(?:['’-][A-Za-z0-9_]+)?|<=|>=|!=|==|[+\-*/=<>^%]")
_NUMBER_RE = re.compile(r"(?<![A-Za-z_0-9])-?\d+(?:\.\d+)?(?:\s*(?:km|m|cm|mm|kg|g|mg|s|ms|hz|khz|mhz|v|a|w|j|k|c|%)(?![A-Za-z]))?", re.IGNORECASE)
_OPERATOR_RE = re.compile(r"<=|>=|!=|==|[+\-*/=<>^%]")

NEGATION_WORDS = frozenset({
    "not",
    "no",
    "never",
    "neither",
    "nor",
    "without",
    "none",
    "nothing",
    "nowhere",
    "cannot",
    "can't",
    "won't",
    "don't",
    "doesn't",
    "didn't",
    "isn't",
    "aren't",
    "wasn't",
    "weren't",
    "except",
    "incorrect",
    "false",
})

STOPWORDS = frozenset({
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "with", "by", "from",
    "which", "what", "who", "whom", "whose", "where", "when", "how", "is", "are",
    "was", "were", "be", "been", "being", "that", "this", "these", "those", "it",
    "its", "as", "and", "or", "if", "then", "following", "option", "correct",
})


@dataclass(frozen=True)
class NormalizedItem:
    item_index: int
    original_text: str
    exact_norm: str
    exact_sha256: str
    tokens: tuple[str, ...]
    content_tokens: tuple[str, ...]
    negations: tuple[str, ...]
    numbers: tuple[str, ...]
    operators: tuple[str, ...]


def extract_questions_from_text(raw_text: str) -> list[str]:
    """Extract numbered/multiline questions from raw exam text, preserving order."""
    text = unicodedata.normalize("NFKC", raw_text).strip()
    if not text:
        return []
    matches = list(_QUESTION_SPLIT_RE.finditer(text))
    if not matches:
        # Fallback: split on blank lines if no explicit numbering is present.
        blocks = [b.strip() for b in re.split(r"\n\s*\n+", text) if b.strip()]
        return blocks

    items: list[str] = []
    for idx, match in enumerate(matches):
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        chunk = text[start:end].strip()
        if chunk:
            items.append(chunk)
    return items


def normalize_text(text: str, *, strip_leading_number: bool = True) -> str:
    """Normalize text while preserving math operators, numbers, and negations."""
    norm = unicodedata.normalize("NFKC", text)
    if strip_leading_number:
        norm = _LEADING_NUM_RE.sub("", norm, count=1)
    # Normalize option markers like "(A) foo" -> "a) foo"
    norm = _OPTION_PREFIX_RE.sub(lambda m: f"{m.group(1).lower()}) ", norm)
    norm = norm.lower()
    # Collapse whitespace
    norm = re.sub(r"\s+", " ", norm).strip()
    # Strip trailing harmless punctuation only (keep operators/numbers intact)
    norm = norm.rstrip(" .;,")
    return norm


def normalize_question_content(content: QuestionContent) -> str:
    """Canonical text representation of a bank QuestionContent for matching."""
    opts = " ".join(f"{o.label.value.lower()}) {o.text}" for o in sorted(content.options, key=lambda x: x.label.value))
    return normalize_text(f"{content.stem} {opts}", strip_leading_number=False)


def build_normalized_item(text: str, *, item_index: int, strip_leading_number: bool = True) -> NormalizedItem:
    exact_norm = normalize_text(text, strip_leading_number=strip_leading_number)
    digest = hashlib.sha256(exact_norm.encode("utf-8")).hexdigest()
    tokens = tuple(_TOKEN_RE.findall(exact_norm))
    content_tokens = tuple(t for t in tokens if t not in STOPWORDS and len(t) > 1)
    negations = tuple(sorted(t for t in tokens if t in NEGATION_WORDS))
    numbers = tuple(sorted(m.group(0).lower().strip() for m in _NUMBER_RE.finditer(exact_norm)))
    operators = tuple(sorted(_OPERATOR_RE.findall(exact_norm)))
    return NormalizedItem(
        item_index=item_index,
        original_text=text,
        exact_norm=exact_norm,
        exact_sha256=digest,
        tokens=tokens,
        content_tokens=content_tokens,
        negations=negations,
        numbers=numbers,
        operators=operators,
    )


def deduplicate_normalized_items(items: Sequence[NormalizedItem]) -> tuple[list[NormalizedItem], dict[str, list[int]]]:
    """Return unique normalized items (first occurrence order) + mapping exact_sha256 -> all item_indices."""
    unique: list[NormalizedItem] = []
    occurrences: dict[str, list[int]] = {}
    for item in items:
        if item.exact_sha256 not in occurrences:
            occurrences[item.exact_sha256] = [item.item_index]
            unique.append(item)
        else:
            occurrences[item.exact_sha256].append(item.item_index)
    return unique, occurrences


def detect_meaningful_changes(leak_item: NormalizedItem, bank_item: NormalizedItem) -> tuple[str, ...]:
    """Detect semantic-altering differences (negation, numbers/units, operators)."""
    flags: list[str] = []
    if leak_item.negations != bank_item.negations:
        flags.append("negation_changed")
    if leak_item.numbers != bank_item.numbers:
        # A value present in the leak but not in the bank item contradicts it (a different question / decoy).
        # A value that is merely missing or garbled in transcription does not (D048).
        extra = Counter(leak_item.numbers) - Counter(bank_item.numbers)
        flags.append("numeric_or_unit_changed" if extra else "numeric_value_missing")
    if leak_item.operators != bank_item.operators:
        flags.append("operator_changed")
    return tuple(flags)


CONTRADICTING_CHANGES = frozenset({"negation_changed", "numeric_or_unit_changed", "operator_changed"})


def contradicts_bank(changes) -> bool:
    """True if a detected change means the leaked item is a different question from its nearest bank item."""
    return any(c in CONTRADICTING_CHANGES for c in changes)
