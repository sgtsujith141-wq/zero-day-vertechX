"""Deterministic synthetic exam world and labeled leak simulator (Member 3).

Independent of Member 2's paper_engine so Member 3 tests and benchmarks run
standalone. Ground truth is stored separately from LeakSubmission.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Sequence

from backend.schemas.canonical import canonical_sha256, sha256_hex
from backend.schemas.common import (
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
    NUM_TOPICS,
    QUESTIONS_PER_PAPER,
    QUESTIONS_PER_TOPIC_PER_PAPER,
)
from backend.schemas.models import (
    CentreAssignment,
    LeakSubmission,
    OptionLabel,
    Paper,
    PaperStatus,
    ProtectedQuestionMetadata,
    Question,
    QuestionContent,
    QuestionOption,
)


@dataclass(frozen=True)
class LeakGroundTruth:
    scenario: str
    source_paper_ids: tuple[str, ...]
    source_setter_ids: tuple[str, ...]
    expected_source_class: str
    true_question_ids: tuple[str | None, ...]
    measured_edit_fraction: float
    measured_decoy_fraction: float


@dataclass(frozen=True)
class SyntheticCase:
    submission: LeakSubmission
    ground_truth: LeakGroundTruth


@dataclass(frozen=True)
class SyntheticExamWorld:
    exam_id: str
    bank: tuple[Question, ...]
    papers: tuple[Paper, ...]
    assignments: tuple[CentreAssignment, ...]


_TOPICS_VOCAB = {
    "T01": ("kinematics", "velocity", "acceleration", "momentum", "projectile", "displacement", "torque", "inertia"),
    "T02": ("thermodynamics", "entropy", "enthalpy", "carnot", "isothermal", "adiabatic", "kelvin", "heat"),
    "T03": ("electromagnetism", "faraday", "inductance", "capacitance", "maxwell", "flux", "solenoid", "ampere"),
    "T04": ("optics", "refraction", "diffraction", "interference", "wavelength", "snell", "polarizer", "prism"),
    "T05": ("calculus", "derivative", "integral", "eigenvalue", "jacobian", "gradient", "convergent", "taylor"),
    "T06": ("algebra", "polynomial", "determinant", "orthogonal", "matrix", "bijection", "quotient", "vector"),
    "T07": ("organic", "alkene", "carbonyl", "nucleophile", "enantiomer", "ester", "benzene", "polymer"),
    "T08": ("inorganic", "coordination", "ligand", "oxidation", "orbital", "halide", "lanthanide", "crystal"),
    "T09": ("algorithms", "dijkstra", "quicksort", "amortized", "bipartite", "recursion", "heapsort", "hash"),
    "T10": ("security", "ciphertext", "ephemeral", "merkle", "signature", "nonce", "entropy", "authentication"),
}

def generate_synthetic_bank(
    *,
    num_questions: int = 3000,
    num_setters: int = 40,
    seed: int = 42,
) -> tuple[Question, ...]:
    """Generate a deterministic question bank with 10 topics and balanced setters."""
    rng = random.Random(seed)
    questions: list[Question] = []
    for idx in range(num_questions):
        qid = f"Q{idx + 1:04d}"
        topic_idx = (idx % NUM_TOPICS) + 1
        topic_id = f"T{topic_idx:02d}"
        setter_idx = (idx % num_setters) + 1
        setter_id = f"S{setter_idx:02d}"

        vocab = _TOPICS_VOCAB[topic_id]
        w1, w2, w3 = rng.sample(vocab, 3)
        val_a = rng.randint(12, 95)
        val_b = rng.randint(2, 19)
        stem_style = rng.randrange(3)
        if stem_style == 0:
            stem = (
                f"In a {w1} study, the {w2} parameter is {val_a} units and the "
                f"{w3} factor is {val_b}. Determine the resulting quantity."
            )
        elif stem_style == 1:
            stem = (
                f"A system has a {w3} factor of {val_b} and a {w2} measurement "
                f"of {val_a} units. What quantity is relevant to {w1}?"
            )
        else:
            stem = (
                f"Given {val_a} units for {w2} and a {w3} factor of {val_b}, "
                f"which quantity should be evaluated in {w1}?"
            )
        options = [
            QuestionOption(label=OptionLabel.A, text=f"{val_a + val_b} {w1} units"),
            QuestionOption(label=OptionLabel.B, text=f"{val_a * val_b} {w2} units"),
            QuestionOption(label=OptionLabel.C, text=f"{abs(val_a - val_b)} {w3} units"),
            QuestionOption(label=OptionLabel.D, text=f"{val_a + 2 * val_b} composite units"),
        ]
        content = QuestionContent(
            question_id=qid,
            topic_id=topic_id,
            stem=stem,
            options=options,
        )
        protected = ProtectedQuestionMetadata(
            question_id=qid,
            setter_id=setter_id,
            correct_option=rng.choice(list(OptionLabel)),
            difficulty=round(rng.uniform(-2.5, 2.5), 3),
            content_sha256=canonical_sha256(content),
        )
        questions.append(Question(content=content, protected=protected))
    return tuple(questions)


def generate_synthetic_world(
    *,
    exam_id: str = "EX-BENCH2026",
    num_questions: int = 3000,
    num_centres: int = 500,
    seed: int = 42,
) -> SyntheticExamWorld:
    """Generate bank, 3*num_centres valid Papers, and num_centres CentreAssignments."""
    rng = random.Random(seed)
    bank = generate_synthetic_bank(num_questions=num_questions, num_setters=40, seed=seed)
    by_topic: dict[str, list[Question]] = {f"T{t:02d}": [] for t in range(1, NUM_TOPICS + 1)}
    for q in bank:
        by_topic[q.content.topic_id].append(q)

    num_papers = num_centres * 3
    papers: list[Paper] = []

    for p_idx in range(num_papers):
        pid = f"P{p_idx + 1:04d}"
        chosen_qids: list[str] = []
        setter_counts: dict[str, int] = {}
        topic_counts = {f"T{t:02d}": QUESTIONS_PER_TOPIC_PER_PAPER for t in range(1, NUM_TOPICS + 1)}

        for t in range(1, NUM_TOPICS + 1):
            tid = f"T{t:02d}"
            pool = list(by_topic[tid])
            rng.shuffle(pool)
            picked = 0
            for q in pool:
                sid = q.protected.setter_id
                if setter_counts.get(sid, 0) >= MAX_QUESTIONS_PER_SETTER_PER_PAPER:
                    continue
                chosen_qids.append(q.content.question_id)
                setter_counts[sid] = setter_counts.get(sid, 0) + 1
                picked += 1
                if picked == QUESTIONS_PER_TOPIC_PER_PAPER:
                    break
            if picked < QUESTIONS_PER_TOPIC_PER_PAPER:
                raise RuntimeError(f"Insufficient questions in {tid} to satisfy setter cap.")

        assert len(chosen_qids) == QUESTIONS_PER_PAPER
        status = PaperStatus.SELECTED if (p_idx % 3 == 0) else PaperStatus.CANDIDATE
        papers.append(
            Paper(
                paper_id=pid,
                exam_id=exam_id,
                status=status,
                question_ids=chosen_qids,
                topic_counts=topic_counts,
                setter_counts=setter_counts,
                generator_version="sim-1.0.0",
                generation_seed=seed + p_idx,
                paper_sha256=canonical_sha256(chosen_qids),
            )
        )

    assignments: list[CentreAssignment] = []
    for c_idx in range(num_centres):
        cid = f"C{c_idx + 1:03d}"
        cands = [papers[3 * c_idx + j].paper_id for j in range(3)]
        sel = cands[0]
        sel_comm = sha256_hex(f"{exam_id}:{cid}:{sel}".encode("utf-8"))
        leaf = sha256_hex(f"leaf:{exam_id}:{cid}:{sel}".encode("utf-8"))
        assignments.append(
            CentreAssignment(
                assignment_id=f"AS-{c_idx + 1:04d}",
                exam_id=exam_id,
                centre_id=cid,
                candidate_paper_ids=cands,
                selection_commitment=sel_comm,
                selected_paper_id=sel,
                frozen=True,
                frozen_at="2026-12-10T08:00:00Z",
                merkle_leaf_sha256=leaf,
            )
        )

    return SyntheticExamWorld(
        exam_id=exam_id,
        bank=bank,
        papers=tuple(papers),
        assignments=tuple(assignments),
    )


def _apply_word_edits(text: str, rng: random.Random, target_frac: float = 0.08) -> tuple[str, float]:
    words = text.split()
    if not words:
        return text, 0.0
    n_edits = max(1, min(len(words) // 5, round(len(words) * target_frac)))
    indices = rng.sample(range(len(words)), min(n_edits, len(words)))
    out = list(words)
    for i in indices:
        # Preserve question_id/numbers by substituting non-numeric words when possible
        out[i] = "alt_" + out[i].strip(".,")
    return " ".join(out), len(indices) / len(words)


def _make_decoy(rng: random.Random) -> str:
    topic_id = rng.choice(tuple(_TOPICS_VOCAB))
    topic_term = rng.choice(_TOPICS_VOCAB[topic_id])
    return (
        f"A laboratory report on {topic_term} compares two trials with a "
        f"{rng.randint(2, 19)}% measurement uncertainty. Identify one limitation "
        f"of the method and suggest how the experiment could be improved."
    )


def generate_synthetic_case(
    world: SyntheticExamWorld,
    scenario: str,
    *,
    leak_id: str = "LK-SIM1",
    seed: int = 100,
) -> SyntheticCase:
    """Generate a labeled synthetic leak case for any of the 16 required scenarios."""
    rng = random.Random(seed)
    q_map = {q.content.question_id: q for q in world.bank}
    selected_papers = [p for p in world.papers if p.status == PaperStatus.SELECTED]
    p0 = selected_papers[0]
    p1 = selected_papers[min(1, len(selected_papers) - 1)]
    p2 = selected_papers[min(2, len(selected_papers) - 1)]

    items: list[str] = []
    true_qids: list[str | None] = []
    source_papers: tuple[str, ...] = ()
    source_setters: tuple[str, ...] = ()
    expected_class = "single_paper"
    edit_fracs: list[float] = []
    decoy_count = 0
    desc = f"Synthetic scenario: {scenario}"

    def add_q(qid: str, edit: bool = False) -> None:
        stem = q_map[qid].content.stem
        if edit:
            stem, ef = _apply_word_edits(stem, rng, target_frac=0.08)
            edit_fracs.append(ef)
        items.append(stem)
        true_qids.append(qid)

    if scenario == "clean_single_paper":
        for qid in p0.question_ids[:40]:
            add_q(qid)
        source_papers = (p0.paper_id,)
    elif scenario == "partial_leak":
        for qid in p0.question_ids[:35]:
            add_q(qid)
        source_papers = (p0.paper_id,)
    elif scenario == "min_20_question_leak":
        for qid in p0.question_ids[:20]:
            add_q(qid)
        source_papers = (p0.paper_id,)
    elif scenario == "max_90_question_leak":
        for qid in p0.question_ids[:90]:
            add_q(qid)
        source_papers = (p0.paper_id,)
    elif scenario == "mixed_two_papers":
        p0_only = [q for q in p0.question_ids if q not in set(p1.question_ids)][:15]
        p1_only = [q for q in p1.question_ids if q not in set(p0.question_ids)][:15]
        for qid in p0_only + p1_only:
            add_q(qid)
        source_papers = (p0.paper_id, p1.paper_id)
        expected_class = "mixed_papers"
    elif scenario == "mixed_three_papers":
        s0, s1, s2 = set(p0.question_ids), set(p1.question_ids), set(p2.question_ids)
        q0 = [q for q in p0.question_ids if q not in s1 and q not in s2][:10]
        q1 = [q for q in p1.question_ids if q not in s0 and q not in s2][:10]
        q2 = [q for q in p2.question_ids if q not in s0 and q not in s1][:10]
        for qid in q0 + q1 + q2:
            add_q(qid)
        source_papers = (p0.paper_id, p1.paper_id, p2.paper_id)
        expected_class = "mixed_papers"
    elif scenario == "word_edits_10pct":
        for qid in p0.question_ids[:30]:
            add_q(qid, edit=True)
        source_papers = (p0.paper_id,)
    elif scenario == "decoys_20pct":
        for qid in p0.question_ids[:24]:
            add_q(qid)
        for d in range(6):
            items.append(_make_decoy(rng))
            true_qids.append(None)
            decoy_count += 1
        source_papers = (p0.paper_id,)
    elif scenario == "reordered_leak":
        shuffled = list(p0.question_ids[:30])
        rng.shuffle(shuffled)
        for qid in shuffled:
            add_q(qid)
        source_papers = (p0.paper_id,)
    elif scenario == "setter_memory_leak":
        target_setter = "S01"
        s_qs = [q.content.question_id for q in world.bank if q.protected.setter_id == target_setter][:25]
        for qid in s_qs:
            add_q(qid)
        source_setters = (target_setter,)
        expected_class = "setter_memory"
    elif scenario == "fabricated_leak":
        for d in range(25):
            items.append(_make_decoy(rng))
            true_qids.append(None)
            decoy_count += 1
        expected_class = "fabricated"
    elif scenario == "duplicate_questions_leak":
        for qid in p0.question_ids[:20]:
            add_q(qid)
        for qid in p0.question_ids[:5]:
            add_q(qid)
        source_papers = (p0.paper_id,)
    elif scenario == "forged_paper_id_leak":
        p0_only = [q for q in p0.question_ids if q not in set(p1.question_ids)][:25]
        for qid in p0_only:
            add_q(qid)
        desc = f"Forged header claiming {p1.paper_id}"
        source_papers = (p0.paper_id,)
    elif scenario in ("ambiguous_overlapping_papers", "overlapping_candidate_papers"):
        # Pick questions shared across multiple papers
        q_counts: dict[str, int] = {}
        for p in world.papers:
            for qid in p.question_ids:
                q_counts[qid] = q_counts.get(qid, 0) + 1
        shared = sorted(q_counts.keys(), key=lambda q: -q_counts[q])[:20]
        for qid in shared:
            add_q(qid)
        expected_class = "inconclusive"
    elif scenario == "rare_source_questions":
        # Pick questions in p0 with lowest candidate df
        q_counts = {}
        for p in world.papers:
            for qid in p.question_ids:
                q_counts[qid] = q_counts.get(qid, 0) + 1
        rare = sorted(p0.question_ids, key=lambda q: q_counts.get(q, 0))[:25]
        for qid in rare:
            add_q(qid)
        source_papers = (p0.paper_id,)
    else:
        raise ValueError(f"Unknown synthetic scenario: {scenario}")

    sub = LeakSubmission(
        leak_id=leak_id,
        exam_id=world.exam_id,
        received_at="2026-12-10T12:00:00Z",
        source_description=desc,
        items=items,
    )
    gt = LeakGroundTruth(
        scenario=scenario,
        source_paper_ids=source_papers,
        source_setter_ids=source_setters,
        expected_source_class=expected_class,
        true_question_ids=tuple(true_qids),
        measured_edit_fraction=round(sum(edit_fracs) / len(edit_fracs), 4) if edit_fracs else 0.0,
        measured_decoy_fraction=round(decoy_count / max(len(items), 1), 4),
    )
    return SyntheticCase(submission=sub, ground_truth=gt)
