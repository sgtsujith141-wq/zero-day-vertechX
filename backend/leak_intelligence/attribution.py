"""Source attribution engine: weighting, ordering, single/mixed papers, and setter memory."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from typing import Sequence

from backend.schemas.common import (
    LEAK_MAX_SOURCE_PAPERS,
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
)
from backend.schemas.models import (
    CentreAssignment,
    LeakItemMatchType,
    LeakSourceClass,
    Paper,
    PaperAttribution,
    PaperStatus,
    Question,
    SetterAttribution,
)

from .fingerprints import FingerprintAssessment
from .matching import DetailedItemMatch
from .normalization import contradicts_bank
from .uncertainty import (
    PAPER_SCORE_METHOD,
    SETTER_SCORE_METHOD,
    StatisticalModelConfig,
    heuristic,
    softmax_log_scores,
)


@dataclass(frozen=True)
class FrequencyWeights:
    candidate_weights: dict[str, float]
    selected_weights: dict[str, float]
    candidate_df: dict[str, int]
    selected_df: dict[str, int]
    num_candidate_papers: int
    num_selected_papers: int


@dataclass(frozen=True)
class OrderMetrics:
    lcs_ratio: float
    longest_contiguous_block: int
    shared_count: int


@dataclass(frozen=True)
class AttributionOutcome:
    source_class: LeakSourceClass
    paper_attributions: tuple[PaperAttribution, ...]
    setter_attributions: tuple[SetterAttribution, ...]
    overall_confidence: float
    competing_explanations: tuple[str, ...]
    supporting_evidence: tuple[str, ...]
    conflicting_evidence: tuple[str, ...]
    limitations: tuple[str, ...]
    # Uncalibrated heuristic ranking scores of the unknown / fabricated hypotheses (NOT probabilities).
    unknown_source_score: float
    fabricated_source_score: float
    weights: FrequencyWeights


def compute_frequency_weights(papers: Sequence[Paper]) -> FrequencyWeights:
    """Compute log inverse-frequency weights across candidate and selected papers."""
    cand_df: dict[str, int] = defaultdict(int)
    sel_df: dict[str, int] = defaultdict(int)
    n_cand = len(papers)
    n_sel = 0
    for p in papers:
        is_sel = p.status == PaperStatus.SELECTED
        if is_sel:
            n_sel += 1
        for qid in set(p.question_ids):
            cand_df[qid] += 1
            if is_sel:
                sel_df[qid] += 1

    cand_w = {
        qid: math.log((n_cand + 1.0) / (df + 1.0)) + 1.0
        for qid, df in cand_df.items()
    }
    sel_w = {
        qid: math.log((max(n_sel, 1) + 1.0) / (df + 1.0)) + 1.0
        for qid, df in sel_df.items()
    }
    return FrequencyWeights(
        candidate_weights=cand_w,
        selected_weights=sel_w,
        candidate_df=dict(cand_df),
        selected_df=dict(sel_df),
        num_candidate_papers=n_cand,
        num_selected_papers=n_sel,
    )


def compute_order_metrics(leak_qids: Sequence[str], paper_qids: Sequence[str]) -> OrderMetrics:
    """Compute LCS ratio and longest contiguous block on deduplicated matched question IDs."""
    paper_pos = {qid: idx for idx, qid in enumerate(paper_qids)}
    seq = [paper_pos[qid] for qid in leak_qids if qid in paper_pos]
    n = len(seq)
    if n == 0:
        return OrderMetrics(lcs_ratio=0.0, longest_contiguous_block=0, shared_count=0)
    if n == 1:
        return OrderMetrics(lcs_ratio=1.0, longest_contiguous_block=1, shared_count=1)

    # Longest Increasing Subsequence in seq (equivalent to LCS with sorted paper order)
    tails: list[int] = []
    for x in seq:
        lo, hi = 0, len(tails)
        while lo < hi:
            mid = (lo + hi) // 2
            if tails[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        if lo == len(tails):
            tails.append(x)
        else:
            tails[lo] = x
    lcs_len = len(tails)

    # Longest contiguous increasing block (adjacent in paper_qids or strictly increasing consecutive)
    best_block = 1
    cur_block = 1
    for i in range(1, n):
        if seq[i] > seq[i - 1]:
            cur_block += 1
            best_block = max(best_block, cur_block)
        else:
            cur_block = 1

    return OrderMetrics(
        lcs_ratio=lcs_len / n,
        longest_contiguous_block=best_block,
        shared_count=n,
    )


class SourceAttributionEngine:
    """Attributes matched leak items to papers, mixed coalitions (<=3), or setter memory."""

    def __init__(self, config: StatisticalModelConfig | None = None) -> None:
        self.config = config or StatisticalModelConfig()

    def attribute(
        self,
        matches: Sequence[DetailedItemMatch],
        bank: Sequence[Question],
        papers: Sequence[Paper],
        assignments: Sequence[CentreAssignment],
        fingerprints: FingerprintAssessment,
    ) -> AttributionOutcome:
        weights = compute_frequency_weights(papers)
        q_setter = {q.content.question_id: q.protected.setter_id for q in bank}

        # Deduplicated matched items for attribution scoring (duplicates retain evidence, don't inflate)
        unique_matched: list[DetailedItemMatch] = []
        seen_qids: set[str] = set()
        ordered_leak_qids: list[str] = []
        decoy_or_unmatched = 0
        total_unique_items = 0
        altered_items: list[str] = []

        for m in matches:
            if m.duplicate_of_index is not None:
                continue
            total_unique_items += 1
            if (m.match_type in (LeakItemMatchType.EXACT, LeakItemMatchType.EDITED) and m.question_id
                    and contradicts_bank(m.meaningful_changes)):
                # A value/negation/operator change makes it a DIFFERENT question (possible decoy): it is
                # reported as conflicting evidence and never used as evidence for the original's paper (D048).
                decoy_or_unmatched += 1
                altered_items.append(f"item {m.item_index} resembles {m.question_id} but "
                                     f"{', '.join(m.meaningful_changes)}")
            elif m.match_type in (LeakItemMatchType.EXACT, LeakItemMatchType.EDITED) and m.question_id:
                if m.question_id not in seen_qids:
                    seen_qids.add(m.question_id)
                    unique_matched.append(m)
                    ordered_leak_qids.append(m.question_id)
            else:
                decoy_or_unmatched += 1

        matched_qids = seen_qids
        num_matched = len(unique_matched)
        total_items = max(total_unique_items, 1)

        # Map paper -> centres from assignments
        paper_to_centres: dict[str, list[str]] = defaultdict(list)
        selected_paper_ids: set[str] = set()
        for a in assignments:
            paper_to_centres[a.selected_paper_id].append(a.centre_id)
            selected_paper_ids.add(a.selected_paper_id)

        supporting: list[str] = []
        conflicting: list[str] = list(fingerprints.conflicting_claims)
        if altered_items:
            conflicting.append(f"{len(altered_items)} item(s) resemble bank questions but change numbers, negation or "
                               f"operators; they were excluded from attribution: " + "; ".join(altered_items[:5]))
        competing: list[str] = []
        limitations: list[str] = [
            "Release records (actually decrypted/disseminated vs merely selected/assigned) are not in the Phase 1 contract; selected papers are treated as candidate exposure only.",
            "Attribution values are uncalibrated heuristic ranking scores (score_kind=heuristic_score), conditional on the supplied candidate papers and synthetic priors; they are not probabilities, carry no credible interval, and are not evidence of individual guilt.",
        ]
        if fingerprints.notes:
            limitations.extend(fingerprints.notes)

        # Short-circuit: fabricated or zero matches
        if num_matched == 0 or (num_matched / total_items) < 0.15:
            return AttributionOutcome(
                source_class=LeakSourceClass.FABRICATED if num_matched == 0 else LeakSourceClass.INCONCLUSIVE,
                paper_attributions=(),
                setter_attributions=(),
                overall_confidence=round(0.85 if num_matched == 0 else 0.35, 4),
                competing_explanations=("H_fabricated / unknown: insufficient bank-matched items.",),
                supporting_evidence=(f"{num_matched}/{total_items} unique items matched the question bank.",),
                conflicting_evidence=tuple(conflicting),
                limitations=tuple(limitations),
                # fixed heuristic scores for the short-circuit (no hypothesis ranking was run)
                unknown_source_score=0.15 if num_matched == 0 else 0.55,
                fabricated_source_score=0.85 if num_matched == 0 else 0.45,
                weights=weights,
            )

        # Inverted index: qid -> papers
        qid_to_papers: dict[str, list[Paper]] = defaultdict(list)
        paper_map: dict[str, Paper] = {}
        for p in papers:
            paper_map[p.paper_id] = p
            for qid in set(p.question_ids):
                if qid in matched_qids:
                    qid_to_papers[qid].append(p)

        mean_w = (sum(weights.candidate_weights.get(q, 1.0) for q in matched_qids) / len(matched_qids)
                  if matched_qids else 1.0)
        unexplained_cost = self.config.unexplained_penalty_scale * mean_w

        # Score every candidate paper with >= 1 matched question
        paper_qsets: dict[str, set[str]] = {}
        paper_scores: dict[str, float] = {}
        paper_order: dict[str, OrderMetrics] = {}

        for p in papers:
            pset = set(p.question_ids) & matched_qids
            if not pset:
                continue
            paper_qsets[p.paper_id] = pset
            w_cov = sum(weights.candidate_weights.get(q, 1.0) for q in pset)
            om = compute_order_metrics(ordered_leak_qids, p.question_ids)
            paper_order[p.paper_id] = om
            # Order bonus only strengthens, never penalizes shuffled leaks
            order_bonus = 0.8 * om.lcs_ratio if (om.shared_count >= 4 and om.lcs_ratio > 0.5) else 0.0
            sel_prior = 0.25 if (p.status == PaperStatus.SELECTED or p.paper_id in selected_paper_ids) else 0.0
            fp_bonus = 1.5 if p.paper_id in fingerprints.verified_paper_ids else 0.0
            # Penalize unexplained matched items outside paper
            unexplained = num_matched - len(pset)
            paper_scores[p.paper_id] = w_cov + order_bonus + sel_prior + fp_bonus - unexplained_cost * unexplained

        # Shortlist top-K papers for mixed-source search (avoids 1500 choose 3)
        top_k_pids = [
            pid for pid, _ in sorted(paper_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:25]
        ]

        # Evaluate mixed coalitions of size 2 and 3 over shortlisted papers
        coalition_scores: dict[tuple[str, ...], float] = {}
        for k in (2, 3):
            if len(top_k_pids) < k:
                continue
            # Limit triples to top 15 shortlisted papers for bounded runtime
            pool = top_k_pids[:15] if k == 3 else top_k_pids
            for comb in combinations(pool, k):
                union_q: set[str] = set()
                # Check each paper contributes at least 2 unique questions not in the others
                useful = True
                for pid in comb:
                    others_q = set().union(*(paper_qsets[o] for o in comb if o != pid))
                    exclusive = paper_qsets[pid] - others_q
                    if len(exclusive) < 2:
                        useful = False
                        break
                    union_q |= paper_qsets[pid]
                if not useful:
                    continue
                w_cov = sum(weights.candidate_weights.get(q, 1.0) for q in union_q)
                unexplained = num_matched - len(union_q)
                penalty = self.config.complexity_penalty_per_paper * (k - 1)
                coalition_scores[comb] = w_cov - unexplained_cost * unexplained - penalty

        # Setter-memory hypotheses
        setter_qids: dict[str, set[str]] = defaultdict(set)
        for qid in matched_qids:
            sid = q_setter.get(qid)
            if sid:
                setter_qids[sid].add(qid)

        setter_scores: dict[str, float] = {}
        best_single_cov = max((len(s) for s in paper_qsets.values()), default=0)
        for sid, sqids in setter_qids.items():
            # Setter-memory is plausible when a setter has more items than the per-paper cap (6)
            # OR covers a large share of matched items that no single paper covers.
            w_cov = sum(weights.candidate_weights.get(q, 1.0) for q in sqids)
            unexplained = num_matched - len(sqids)
            enrichment_bonus = 2.0 if len(sqids) > MAX_QUESTIONS_PER_SETTER_PER_PAPER and len(sqids) > best_single_cov else -1.5
            setter_scores[sid] = w_cov - unexplained_cost * unexplained + enrichment_bonus

        # Combine all hypotheses into softmax posterior
        hyp_logs: dict[str, float] = {}
        for pid in top_k_pids[:10]:
            hyp_logs[f"single:{pid}"] = paper_scores[pid]
        best_coalitions = sorted(coalition_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        for comb, sc in best_coalitions:
            hyp_logs[f"mixed:{'+'.join(comb)}"] = sc
        best_setters = sorted(setter_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        for sid, sc in best_setters:
            hyp_logs[f"setter:{sid}"] = sc

        hyp_logs["unknown"] = self.config.unknown_baseline_log_prior + 0.5 * decoy_or_unmatched
        hyp_logs["fabricated"] = self.config.fabricated_log_prior - 0.6 * num_matched + 0.8 * decoy_or_unmatched

        posteriors = softmax_log_scores(hyp_logs, temperature=self.config.temperature)
        best_hyp, best_post = max(posteriors.items(), key=lambda kv: kv[1])

        # Determine source_class and paper_attributions (max 3)
        selected_pids_for_report: list[str] = []
        if best_hyp.startswith("mixed:"):
            source_class = LeakSourceClass.MIXED_PAPERS
            selected_pids_for_report = best_hyp.split(":", 1)[1].split("+")[:LEAK_MAX_SOURCE_PAPERS]
        elif best_hyp.startswith("setter:"):
            source_class = LeakSourceClass.SETTER_MEMORY
            # Include top overlapping papers if any, up to 3
            selected_pids_for_report = top_k_pids[: min(3, len(top_k_pids))]
        elif best_hyp.startswith("single:"):
            # Check if top-2 single papers are nearly tied (ambiguous)
            single_hyps = sorted(
                ((k, v) for k, v in posteriors.items() if k.startswith("single:")),
                key=lambda kv: -kv[1],
            )
            if len(single_hyps) >= 2 and (single_hyps[0][1] - single_hyps[1][1]) < 0.10 and single_hyps[0][1] < 0.55:
                source_class = LeakSourceClass.INCONCLUSIVE
                selected_pids_for_report = [k.split(":", 1)[1] for k, _ in single_hyps[:3]]
            else:
                source_class = LeakSourceClass.SINGLE_PAPER
                selected_pids_for_report = [k.split(":", 1)[1] for k, _ in single_hyps[:3]]
        elif best_hyp == "fabricated":
            source_class = LeakSourceClass.FABRICATED
        else:
            source_class = LeakSourceClass.INCONCLUSIVE
            selected_pids_for_report = top_k_pids[:3]

        # Build PaperAttribution objects
        paper_attributions: list[PaperAttribution] = []
        # Marginalize paper posteriors across single + mixed hypotheses containing pid
        for pid in selected_pids_for_report[:LEAK_MAX_SOURCE_PAPERS]:
            pset = paper_qsets.get(pid, set())
            # Unique evidence: matched questions in pid not in any other candidate paper with >=1 match
            other_union = set().union(*(s for opid, s in paper_qsets.items() if opid != pid)) if len(paper_qsets) > 1 else set()
            unique_ev = len(pset - other_union)
            if source_class == LeakSourceClass.MIXED_PAPERS:
                p_post = min(1.0, sum(v for k, v in posteriors.items() if pid in k))
            else:
                p_post = posteriors.get(f"single:{pid}", 0.0)
            p_post = round(max(0.0, min(1.0, p_post)), 6)
            paper_attributions.append(
                PaperAttribution(
                    paper_id=pid,
                    centre_ids=sorted(set(paper_to_centres.get(pid, []))),
                    matched_question_count=len(pset),
                    unique_evidence_count=unique_ev,
                    **heuristic(p_post, PAPER_SCORE_METHOD),
                )
            )

        # Build SetterAttribution objects (central-only!)
        setter_attributions: list[SetterAttribution] = []
        for sid, sqids in sorted(setter_qids.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:5]:
            s_post = round(max(0.0, min(1.0, posteriors.get(f"setter:{sid}", 0.0))), 6)
            setter_attributions.append(
                SetterAttribution(
                    setter_id=sid,
                    matched_question_count=len(sqids),
                    **heuristic(s_post, SETTER_SCORE_METHOD),
                )
            )

        # Evidence summaries
        supporting.append(f"Matched {num_matched}/{total_items} unique leaked items to the question bank.")
        if paper_attributions:
            top_pa = paper_attributions[0]
            om = paper_order.get(top_pa.paper_id)
            if om and om.shared_count >= 2:
                supporting.append(
                    f"Top paper {top_pa.paper_id} covers {top_pa.matched_question_count} matched items "
                    f"({top_pa.unique_evidence_count} unique), order LCS={om.lcs_ratio:.2f}."
                )
        if decoy_or_unmatched > 0:
            conflicting.append(f"{decoy_or_unmatched}/{total_items} unique items were decoys or unmatched.")

        # Competing explanations: the top 4 overall PLUS the best hypothesis of every family that was evaluated
        # (single / mixed / setter / unknown / fabricated), so a reviewer always sees the alternatives (D048).
        ranked = sorted(posteriors.items(), key=lambda kv: (-kv[1], kv[0]))
        shown = [k for k, _ in ranked[:4]]
        for family in ("single:", "mixed:", "setter:", "unknown", "fabricated"):
            best_of_family = next((k for k, _ in ranked if k.startswith(family)), None)
            if best_of_family is not None and best_of_family not in shown:
                shown.append(best_of_family)
        for k in shown:
            competing.append(f"{k}: heuristic_score={posteriors[k]:.3f} (uncalibrated)")

        if source_class == LeakSourceClass.SETTER_MEMORY:
            limitations.append(
                "Setter-memory hypothesis: the matched items share one setter's portfolio. Authorship is not proof "
                "of disclosure; anyone with access to that portfolio (reviewers, moderators, co-setters, systems) is a "
                "competing explanation, and no individual is identified as responsible.")
        if source_class == LeakSourceClass.INCONCLUSIVE:
            overall_conf = round(min(0.49, best_post), 4)
        else:
            overall_conf = round(max(0.0, min(1.0, best_post * (num_matched / total_items))), 4)

        return AttributionOutcome(
            source_class=source_class,
            paper_attributions=tuple(paper_attributions),
            setter_attributions=tuple(setter_attributions),
            overall_confidence=overall_conf,
            competing_explanations=tuple(competing),
            supporting_evidence=tuple(supporting),
            conflicting_evidence=tuple(conflicting),
            limitations=tuple(limitations),
            unknown_source_score=round(posteriors.get("unknown", 0.0), 6),
            fabricated_source_score=round(posteriors.get("fabricated", 0.0), 6),
            weights=weights,
        )
