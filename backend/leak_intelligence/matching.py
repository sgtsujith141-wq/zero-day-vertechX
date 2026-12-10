"""Exact and fuzzy question matching against a reusable question bank index.

Supports both full-question (stem + options) and stem-only matching, uses
inverted-index candidate retrieval + RapidFuzz reranking, enforces one-to-one
matching for attribution, and flags negation/numeric/operator changes.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Sequence

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from backend.schemas.models import LeakItemMatch, LeakItemMatchType, Question

from .normalization import (
    NormalizedItem,
    build_normalized_item,
    detect_meaningful_changes,
)


@dataclass(frozen=True)
class MatchConfig:
    fuzzy_similarity_threshold: float = 0.72
    max_word_edit_fraction: float = 0.15
    decoy_similarity_threshold: float = 0.45
    ambiguity_margin: float = 0.03
    min_shared_content_tokens: int = 3
    max_candidates_per_item: int = 25
    semantic_flip_penalty: float = 0.12


@dataclass(frozen=True)
class CandidateMatch:
    question_id: str
    similarity: float
    word_edit_fraction: float
    meaningful_changes: tuple[str, ...]
    exact: bool


@dataclass(frozen=True)
class DetailedItemMatch:
    item_index: int
    match_type: LeakItemMatchType
    question_id: str | None
    similarity: float
    estimated_word_edit_fraction: float | None
    ambiguous_candidates: tuple[CandidateMatch, ...] = ()
    meaningful_changes: tuple[str, ...] = ()
    duplicate_of_index: int | None = None

    def to_contract(self) -> LeakItemMatch:
        return LeakItemMatch(
            item_index=self.item_index,
            match_type=self.match_type,
            question_id=self.question_id,
            similarity=round(self.similarity, 6),
            estimated_word_edit_fraction=(
                round(self.estimated_word_edit_fraction, 6)
                if self.estimated_word_edit_fraction is not None
                else None
            ),
        )


@dataclass
class _IndexedQuestion:
    question_id: str
    stem_norm: NormalizedItem
    full_norm: NormalizedItem
    setter_id: str


class QuestionBankIndex:
    """Reusable deterministic index over bank Questions."""

    def __init__(self, bank: Sequence[Question]) -> None:
        self._questions: dict[str, _IndexedQuestion] = {}
        self._exact_stem_index: dict[str, list[str]] = defaultdict(list)
        self._exact_full_index: dict[str, list[str]] = defaultdict(list)
        self._token_index: dict[str, set[str]] = defaultdict(set)

        for idx, q in enumerate(bank):
            qid = q.content.question_id
            stem_norm = build_normalized_item(q.content.stem, item_index=idx, strip_leading_number=False)
            opts_text = " ".join(
                f"{o.label.value.lower()}) {o.text}"
                for o in sorted(q.content.options, key=lambda x: x.label.value)
            )
            full_norm = build_normalized_item(
                f"{q.content.stem} {opts_text}", item_index=idx, strip_leading_number=False
            )
            rec = _IndexedQuestion(
                question_id=qid,
                stem_norm=stem_norm,
                full_norm=full_norm,
                setter_id=q.protected.setter_id,
            )
            self._questions[qid] = rec
            self._exact_stem_index[stem_norm.exact_sha256].append(qid)
            self._exact_full_index[full_norm.exact_sha256].append(qid)
            for tok in set(full_norm.content_tokens):
                self._token_index[tok].add(qid)

    def __len__(self) -> int:
        return len(self._questions)

    def setter_for(self, question_id: str) -> str | None:
        rec = self._questions.get(question_id)
        return rec.setter_id if rec else None

    def match_items(
        self,
        items: Sequence[str],
        config: MatchConfig | None = None,
    ) -> list[DetailedItemMatch]:
        cfg = config or MatchConfig()
        normalized = [build_normalized_item(text, item_index=i) for i, text in enumerate(items)]

        # Track duplicates in leak so repeated items don't inflate evidence.
        seen_hashes: dict[str, int] = {}
        per_item_candidates: list[list[CandidateMatch]] = []

        for norm_item in normalized:
            cands = self._retrieve_and_score(norm_item, cfg)
            per_item_candidates.append(cands)

        # One-to-one assignment for unique items (highest similarity first).
        unique_indices: list[int] = []
        dup_of: dict[int, int] = {}
        for norm_item in normalized:
            if norm_item.exact_sha256 in seen_hashes:
                dup_of[norm_item.item_index] = seen_hashes[norm_item.exact_sha256]
            else:
                seen_hashes[norm_item.exact_sha256] = norm_item.item_index
                unique_indices.append(norm_item.item_index)

        # Build candidate pairs (similarity, item_index, cand_idx) for greedy 1-to-1 matching
        claimed_qids: set[str] = set()
        assigned_match: dict[int, CandidateMatch | None] = {}

        # Sort unique items by their best candidate score descending
        scored_items = sorted(
            unique_indices,
            key=lambda idx: per_item_candidates[idx][0].similarity if per_item_candidates[idx] else 0.0,
            reverse=True,
        )

        for idx in scored_items:
            cands = per_item_candidates[idx]
            if not cands:
                assigned_match[idx] = None
                continue
            top = cands[0]
            # Exact duplicate stems in bank: cannot arbitrarily attribute to one if >1 exact match
            if top.exact and len([c for c in cands if c.exact]) > 1:
                assigned_match[idx] = top
                continue
            chosen: CandidateMatch | None = None
            for cand in cands:
                if cand.question_id not in claimed_qids:
                    chosen = cand
                    break
            if chosen is not None and chosen.similarity >= cfg.fuzzy_similarity_threshold:
                claimed_qids.add(chosen.question_id)
                assigned_match[idx] = chosen
            else:
                assigned_match[idx] = cands[0]

        results: list[DetailedItemMatch] = []
        for idx, norm_item in enumerate(normalized):
            cands = per_item_candidates[idx]
            if idx in dup_of:
                orig_idx = dup_of[idx]
                orig_res = results[orig_idx]
                results.append(
                    DetailedItemMatch(
                        item_index=idx,
                        match_type=orig_res.match_type,
                        question_id=orig_res.question_id,
                        similarity=orig_res.similarity,
                        estimated_word_edit_fraction=orig_res.estimated_word_edit_fraction,
                        ambiguous_candidates=orig_res.ambiguous_candidates,
                        meaningful_changes=orig_res.meaningful_changes,
                        duplicate_of_index=orig_idx,
                    )
                )
                continue

            best = assigned_match.get(idx)
            if best is None:
                results.append(
                    DetailedItemMatch(
                        item_index=idx,
                        match_type=LeakItemMatchType.DECOY,
                        question_id=None,
                        similarity=0.0,
                        estimated_word_edit_fraction=None,
                    )
                )
                continue

            # Ambiguous candidates within margin
            ambiguous = tuple(
                c for c in cands
                if abs(best.similarity - c.similarity) <= cfg.ambiguity_margin
                and c.similarity >= cfg.fuzzy_similarity_threshold
            )

            if best.exact and not best.meaningful_changes:
                # If multiple bank questions have identical normalized text, preserve ambiguity
                if len(ambiguous) > 1:
                    results.append(
                        DetailedItemMatch(
                            item_index=idx,
                            match_type=LeakItemMatchType.EXACT,
                            question_id=best.question_id,
                            similarity=1.0,
                            estimated_word_edit_fraction=None,
                            ambiguous_candidates=ambiguous,
                        )
                    )
                else:
                    results.append(
                        DetailedItemMatch(
                            item_index=idx,
                            match_type=LeakItemMatchType.EXACT,
                            question_id=best.question_id,
                            similarity=1.0,
                            estimated_word_edit_fraction=None,
                        )
                    )
            elif (
                best.similarity >= cfg.fuzzy_similarity_threshold
                and best.word_edit_fraction <= cfg.max_word_edit_fraction
            ):
                results.append(
                    DetailedItemMatch(
                        item_index=idx,
                        match_type=LeakItemMatchType.EDITED,
                        question_id=best.question_id,
                        similarity=best.similarity,
                        estimated_word_edit_fraction=best.word_edit_fraction,
                        ambiguous_candidates=ambiguous if len(ambiguous) > 1 else (),
                        meaningful_changes=best.meaningful_changes,
                    )
                )
            elif best.similarity < cfg.decoy_similarity_threshold:
                results.append(
                    DetailedItemMatch(
                        item_index=idx,
                        match_type=LeakItemMatchType.DECOY,
                        question_id=None,
                        similarity=best.similarity,
                        estimated_word_edit_fraction=None,
                    )
                )
            else:
                results.append(
                    DetailedItemMatch(
                        item_index=idx,
                        match_type=LeakItemMatchType.UNMATCHED,
                        question_id=None,
                        similarity=best.similarity,
                        estimated_word_edit_fraction=best.word_edit_fraction,
                        ambiguous_candidates=ambiguous,
                        meaningful_changes=best.meaningful_changes,
                    )
                )

        return results

    def _retrieve_and_score(self, leak_item: NormalizedItem, cfg: MatchConfig) -> list[CandidateMatch]:
        # 1. Exact hash lookup (full or stem-only)
        exact_qids = self._exact_full_index.get(leak_item.exact_sha256) or self._exact_stem_index.get(
            leak_item.exact_sha256
        )
        if exact_qids:
            return [
                CandidateMatch(
                    question_id=qid,
                    similarity=1.0,
                    word_edit_fraction=0.0,
                    meaningful_changes=(),
                    exact=True,
                )
                for qid in sorted(exact_qids)
            ]

        # 2. Inverted token index retrieval
        token_counts: dict[str, int] = defaultdict(int)
        leak_content_set = set(leak_item.content_tokens)
        for tok in leak_content_set:
            for qid in self._token_index.get(tok, ()):
                token_counts[qid] += 1

        # Filter out generic 1-2 token overlaps unless item itself is very short
        min_req = min(cfg.min_shared_content_tokens, max(1, len(leak_content_set) // 2))
        shortlist = [
            qid for qid, cnt in sorted(token_counts.items(), key=lambda kv: (-kv[1], kv[0]))
            if cnt >= min_req
        ][: cfg.max_candidates_per_item]

        if not shortlist:
            return []

        scored: list[CandidateMatch] = []
        for qid in shortlist:
            rec = self._questions[qid]
            # Compare against both stem_norm and full_norm, pick best structural alignment
            cand_stem = self._score_pair(leak_item, rec.stem_norm, qid, cfg)
            cand_full = self._score_pair(leak_item, rec.full_norm, qid, cfg)
            best = cand_full if cand_full.similarity >= cand_stem.similarity else cand_stem
            scored.append(best)

        scored.sort(key=lambda c: (-c.similarity, c.word_edit_fraction, c.question_id))
        return scored

    def _score_pair(
        self,
        leak_item: NormalizedItem,
        bank_item: NormalizedItem,
        qid: str,
        cfg: MatchConfig,
    ) -> CandidateMatch:
        if leak_item.exact_sha256 == bank_item.exact_sha256:
            return CandidateMatch(
                question_id=qid,
                similarity=1.0,
                word_edit_fraction=0.0,
                meaningful_changes=(),
                exact=True,
            )

        r_ratio = fuzz.ratio(leak_item.exact_norm, bank_item.exact_norm) / 100.0
        r_sort = fuzz.token_sort_ratio(leak_item.exact_norm, bank_item.exact_norm) / 100.0
        r_set = fuzz.token_set_ratio(leak_item.exact_norm, bank_item.exact_norm) / 100.0
        sim = 0.45 * r_ratio + 0.35 * r_sort + 0.20 * r_set

        max_words = max(len(leak_item.tokens), len(bank_item.tokens), 1)
        word_edits = Levenshtein.distance(leak_item.tokens, bank_item.tokens)
        edit_frac = word_edits / max_words

        changes = detect_meaningful_changes(leak_item, bank_item)
        if changes:
            sim = max(0.0, sim - cfg.semantic_flip_penalty * len(changes))

        return CandidateMatch(
            question_id=qid,
            similarity=min(1.0, sim),
            word_edit_fraction=min(1.0, edit_frac),
            meaningful_changes=changes,
            exact=False,
        )
