# GhostForge architecture (proposed, Phase 0)

Package `backend/paper_engine/` (M2-owned). Tests `tests/paper_engine/`. Shared models only across boundaries.

| Module | Responsibility |
|---|---|
| `topics.py` / `question_bank.py` | Deterministic seeded template bank: 10 topics × 300, 40 setters × 75 (each setter spans topics), 4 options, validated answers, unique stems, `difficulty` b ∈ [-4,4] |
| `rasch.py` | NumPy `P = 1/(1+exp(-(θ-b)))`, vectorised E(θ) for many papers |
| `generator.py` | `CpSatPaperGenerator`: CP-SAT per paper/batch — 9/topic, ≤6/setter, E(θ) window at θ∈{-1,0,1}, overlap & exposure penalties; seeded shuffle of order; `render()` |
| `fairness.py` | `RaschFairnessVerifier` — independent recomputation from bank → `FairnessReport` |
| `exposure.py` | question/setter exposure, pairwise overlap (incidence matrix 1500×3000 → `A·Aᵀ`) |
| `fingerprints.py` | `paper_sha256` (per O1), sorted-combination hash, question→paper index |
| `exporter.py` | Separate outputs: bank (central), answer keys (restricted), papers (central), `DistributedPaper` (answer-free), forensic index (M3), aggregate stats (M4) → `data/` (gitignored) |
| `validator.py` + `cli.py` | Full-scale independent check; `python -m backend.paper_engine.cli generate|validate` |

## Fairness strategy (global, selection-independent)
Fix a target band `[c_θ − 0.25, c_θ + 0.25]` for every paper at each θ, where `c_θ` = bank-mean-based target.
Every one of the 1,500 papers is constrained into the band ⇒ any one-per-centre subset has spread ≤ 0.5.
CP-SAT needs integers: scale P(θ,b) by 10⁴ and tighten the band by the rounding bound (90×0.5e-4) so the
float recomputation in `fairness.py` still holds. Never widen the band to get feasibility.

## Scale strategy
Sequential CP-SAT per paper (90 picks from 3,000 vars, ~1–2 s each with time limit) with exposure
penalties from previously generated papers; papers built in triples with an intra-triple overlap penalty.
Distinctness checked via combination hash; duplicates are rejected and regenerated. Small-scale tests first.

## Limitation
Difficulties are synthetic, not empirically calibrated; fairness is model-based (Rasch) only.
