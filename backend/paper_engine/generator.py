"""CpSatPaperGenerator — implements backend.core.interfaces.PaperGenerator.

Per paper, a bounded CP-SAT model chooses exactly one question from each of the 90
(topic, difficulty-stratum) cells (=> exactly 9 per topic), with
  * <= 6 questions per setter,
  * Rasch E(theta) inside a common band [target +/- HALF_BAND] at theta in {-1, 0, +1}
    (integer-scaled with a rounding safety margin, so the float result is guaranteed),
  * zero overlap with the other papers already in its proposed 3-paper group,
  * objective: minimise cumulative exposure (+ seeded tie-break noise) -> balanced reuse.
Repeated combinations (order-independent) are rejected with a no-good cut and re-solved.
Hard constraints are never relaxed; infeasibility raises.
"""

from __future__ import annotations

import math
import random
import time
from collections import Counter
from typing import Sequence

import numpy as np
from ortools.sat.python import cp_model

from backend.schemas.models import DistributedPaper, Paper, Question

from .config import (
    ABILITY_LEVELS,
    CANDIDATES_PER_CELL,
    CANDIDATES_PER_CENTRE,
    DEFAULT_EXAM_ID,
    FAIRNESS_HALF_BAND,
    GENERATOR_VERSION,
    MAX_QUESTIONS_PER_SETTER_PER_PAPER,
    PROB_SCALE,
    QUESTIONS_PER_PAPER,
    QUESTIONS_PER_TOPIC_PER_PAPER,
)
from .fingerprints import combination_key, paper_sha256
from .rasch import p_correct


class GenerationError(RuntimeError):
    pass


class CpSatPaperGenerator:
    def __init__(
        self,
        exam_id: str = DEFAULT_EXAM_ID,
        half_band: float = FAIRNESS_HALF_BAND,
        candidates_per_cell: int = CANDIDATES_PER_CELL,
        group_size: int = CANDIDATES_PER_CENTRE,
        time_limit_s: float = 600.0,  # wall-clock safety net only; deterministic_time is the real cut-off
        deterministic_time: float = 0.5,
    ) -> None:
        if not 0 < half_band < 0.25:
            raise ValueError("half_band must be in (0, 0.25) so that spread = 2*half_band < 0.5")
        self.exam_id = exam_id
        self.half_band = half_band
        self.k = candidates_per_cell
        self.group_size = group_size
        self.time_limit_s = time_limit_s
        self.deterministic_time = deterministic_time
        self.last_run: dict = {}
        self.last_groups: list[list[str]] = []

    # ------------------------------------------------------------------ generate
    def generate(self, bank: Sequence[Question], num_papers: int, seed: int) -> list[Paper]:
        t_start = time.perf_counter()
        qs = sorted(bank, key=lambda q: q.content.question_id)
        qid = [q.content.question_id for q in qs]
        topic = [q.content.topic_id for q in qs]
        setter = [q.protected.setter_id for q in qs]
        b = np.array([q.protected.difficulty for q in qs], dtype=np.float64)
        n = len(qs)

        # 90 cells: each topic's questions sorted by b, split into 9 contiguous strata.
        cells: list[np.ndarray] = []
        for t in sorted(set(topic)):
            idx = np.array([i for i in range(n) if topic[i] == t])
            idx = idx[np.argsort(b[idx], kind="stable")]
            cells.extend(np.array_split(idx, QUESTIONS_PER_TOPIC_PER_PAPER))
        if len(cells) != QUESTIONS_PER_PAPER:
            raise GenerationError(f"bank yields {len(cells)} cells, expected {QUESTIONS_PER_PAPER}")

        P = np.stack([p_correct(t, b) for t in ABILITY_LEVELS])  # (3, n)
        W = np.rint(P * PROB_SCALE).astype(np.int64)
        target = np.array([sum(P[k, c].mean() for c in cells) for k in range(len(ABILITY_LEVELS))])
        eps = QUESTIONS_PER_PAPER * 0.5 / PROB_SCALE + 1e-9  # worst-case rounding error of the integer sum
        lo = [math.ceil((target[k] - self.half_band + eps) * PROB_SCALE) for k in range(len(ABILITY_LEVELS))]
        hi = [math.floor((target[k] + self.half_band - eps) * PROB_SCALE) for k in range(len(ABILITY_LEVELS))]

        setters = sorted(set(setter))
        s_of = np.array([setters.index(s) for s in setter])
        rng = random.Random(f"ghostforge-gen-{seed}")
        exposure = np.zeros(n, dtype=np.int64)
        seen: set[frozenset[str]] = set()
        papers: list[Paper] = []
        groups: list[list[str]] = []
        stats = Counter()
        solve_times: list[float] = []

        for p_i in range(num_papers):
            if p_i % self.group_size == 0:
                groups.append([])
                mates: set[int] = set()
            pid = f"P{p_i + 1:04d}"
            picked = None
            for attempt, (k_cells, use_mates) in enumerate([(self.k, True), (None, True), (None, False)]):
                if attempt == 2:
                    stats["group_overlap_fallbacks"] += 1
                no_goods: list[list[int]] = []
                while True:
                    res, dt, status = self._solve(cells, exposure, mates if use_mates else set(), k_cells, s_of,
                                                  W, lo, hi, no_goods, rng, seed + p_i)
                    solve_times.append(dt)
                    stats[f"status_{status}"] += 1
                    if res is None:
                        break
                    key = combination_key(qid[i] for i in res)
                    if key in seen:
                        stats["duplicate_repairs"] += 1
                        no_goods.append(res)
                        continue
                    picked = res
                    break
                if picked is not None:
                    break
                stats["candidate_pool_expansions"] += 1
            if picked is None:
                raise GenerationError(f"{pid}: no feasible paper under the hard constraints")

            seen.add(combination_key(qid[i] for i in picked))
            exposure[picked] += 1
            mates.update(picked)
            order = [qid[i] for i in picked]
            rng.shuffle(order)  # independently randomised question order
            papers.append(Paper(
                paper_id=pid,
                exam_id=self.exam_id,
                question_ids=order,
                topic_counts=dict(sorted(Counter(topic[i] for i in picked).items())),
                setter_counts=dict(sorted(Counter(setter[i] for i in picked).items())),
                generator_version=GENERATOR_VERSION,
                generation_seed=seed,
                paper_sha256=paper_sha256(order),
            ))
            groups[-1].append(pid)

        self.last_groups = groups
        total = time.perf_counter() - t_start
        self.last_run = {
            "generator_version": GENERATOR_VERSION,
            "seed": seed,
            "num_papers": num_papers,
            "half_band": self.half_band,
            "target_expected_scores": dict(zip(map(str, ABILITY_LEVELS), map(float, target))),
            "cpsat_solve_seconds_total": round(sum(solve_times), 3),
            "cpsat_solve_seconds_max": round(max(solve_times), 4) if solve_times else 0.0,
            "cpsat_calls": len(solve_times),
            "generation_seconds": round(total, 3),
            "papers_per_second": round(num_papers / total, 2) if total else None,
            **dict(stats),
        }
        return papers

    def _solve(self, cells, exposure, excluded, k_cells, s_of, W, lo, hi, no_goods, rng, solver_seed):
        m = cp_model.CpModel()
        x: dict[int, cp_model.IntVar] = {}
        for c in cells:
            cand = [int(i) for i in c if int(i) not in excluded]
            if not cand:
                return None, 0.0, "EMPTY_CELL"
            if k_cells is not None and len(cand) > k_cells:
                cand.sort(key=lambda i: (exposure[i], rng.random()))
                cand = cand[:k_cells]
            for i in cand:
                x[i] = m.new_bool_var(f"x{i}")
            m.add_exactly_one(x[i] for i in cand)
        by_setter: dict[int, list] = {}
        for i, v in x.items():
            by_setter.setdefault(int(s_of[i]), []).append(v)
        for vs in by_setter.values():
            if len(vs) > MAX_QUESTIONS_PER_SETTER_PER_PAPER:
                m.add(sum(vs) <= MAX_QUESTIONS_PER_SETTER_PER_PAPER)
        for k in range(len(lo)):
            expr = sum(int(W[k, i]) * v for i, v in x.items())
            m.add(expr >= lo[k])
            m.add(expr <= hi[k])
        for ng in no_goods:
            if all(i in x for i in ng):
                m.add(sum(x[i] for i in ng) <= len(ng) - 1)
        m.minimize(sum((int(exposure[i]) * 1000 + rng.randint(0, 999)) * v for i, v in x.items()))
        s = cp_model.CpSolver()
        s.parameters.num_workers = 1  # deterministic for a given seed
        s.parameters.random_seed = solver_seed % (2 ** 31)
        s.parameters.max_time_in_seconds = self.time_limit_s
        s.parameters.max_deterministic_time = self.deterministic_time  # reproducible cut-off; FEASIBLE accepted
        t0 = time.perf_counter()
        st = s.solve(m)
        dt = time.perf_counter() - t0
        name = s.status_name(st)
        if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None, dt, name
        return sorted(i for i, v in x.items() if s.value(v)), dt, name

    # -------------------------------------------------------------------- render
    def render(self, paper: Paper, bank: Sequence[Question]) -> DistributedPaper:
        """Answer-free distributable payload: only shared QuestionContent (no key/difficulty/setter)."""
        by_id = {q.content.question_id: q.content for q in bank}
        return DistributedPaper(
            paper_id=paper.paper_id,
            exam_id=paper.exam_id,
            questions=[by_id[q] for q in paper.question_ids],
        )
