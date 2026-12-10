# GhostForge (M2) handoff

Branch `m2/paper-engine` (from 9c89fa3; **M1 68bd00c not merged** — M1-dependent steps are PENDING, not faked).

## Source
`backend/paper_engine/`: `config.py` (constants from `backend.schemas.common`, topics, strata, band) ·
`templates.py` (55 computational/curated MCQ templates, 10 topics) · `question_bank.py` · `rasch.py` ·
`generator.py` (`CpSatPaperGenerator`) · `fairness.py` (`RaschFairnessVerifier`) · `analytics.py`
(overlap, exposure, `validate_selection`) · `fingerprints.py` · `validator.py` (independent) ·
`integration.py` (M1 adapters) · `exporter.py` (pipeline + artifacts) · `cli.py`.
Tests: `tests/paper_engine/test_bank.py`, `test_generation.py`, `test_fairness.py`, `test_sqlite_ingest.py`.

## Imports / signatures
```python
from backend.paper_engine import make_paper_generator, make_fairness_verifier, build_bank
gen = make_paper_generator()                 # CpSatPaperGenerator(exam_id="EX-DEMO2026"); pass exam_id= to override
papers = gen.generate(bank, 1500, seed)      # list[Paper]; gen.last_groups -> 500 proposed triples; gen.last_run -> perf
dp = gen.render(paper, bank)                 # DistributedPaper (QuestionContent only)
report = make_fairness_verifier().verify(papers, bank, report_id)   # FairnessReport
bank = build_bank(seed)                      # list[Question], Q0001..Q3000
from backend.paper_engine.analytics import validate_selection, overlap_stats, exposure_stats
validate_selection(assignments: list[CentreAssignment] | {centre: paper}, papers, bank, expected=500, candidate_groups=None) -> dict
from backend.paper_engine.integration import run_m1_gate, ingest, ingest_request, allocation_overlap, m1_status
```

## CLI (Windows)
```
.venv\Scripts\python -m backend.paper_engine.cli status
.venv\Scripts\python -m backend.paper_engine.cli bank      [--seed N]
.venv\Scripts\python -m backend.paper_engine.cli generate  [--exam EX-DEMO2026 --seed 2026 --papers 1500 --no-distributed]
.venv\Scripts\python -m backend.paper_engine.cli validate  [--exam ...]     # exit 1 on any mandatory failure
```

## Artifacts — `data/ghostforge/<exam_id>/` (gitignored, never commit)
restricted/ (CENTRAL-ONLY): `bank.json`, `answer_key.json`, `papers.json`, `forensic_index.json`, `ingest_request.json`,
`distributed_papers.jsonl` (answer-free, still confidential pre-release).
reports/ (aggregate, no text/answers): `fairness_report.json`, `candidate_groups.json`, `analytics.json`, `performance.json`, `validation.json`.

## Conventions
- `paper_sha256` = SHA-256(UTF-8 of `",".join(ordered question_ids)`) — verified against `tests/fixtures/paper.json`; M1 helper check pending merge.
- Distinctness uses order-independent `combination_sha256`/frozenset (forensic index only).
- Question `content_sha256` = `canonical_sha256(QuestionContent)` (shared helper).
- Fairness: every paper takes 1 question per (topic, difficulty-stratum) cell and its E(θ) is constrained by CP-SAT to target ± 0.2 at θ = −1, 0, +1 (integer-scaled with rounding margin) ⇒ any subset, incl. any 500-paper selection, has spread ≤ 0.4.

## Measured results (seed 2026, 1,500 papers)
| Metric | Value |
|---|---|
| Spread θ=−1 / 0 / +1 | 0.3990 / 0.3981 / 0.3987 (limit 0.5) |
| Within proposed group overlap | mean 0, max 0 |
| Cross-group overlap | mean 2.65, p50 2, p99 7, max 13; mean Jaccard 0.015 |
| Question exposure | min 44, max 46, mean 45.0, std 0.77, unused 0 |
| Setter exposure | 3,367–3,381 (target 3,375), max 6 per paper |
| CP-SAT | 1,500 calls, all OPTIMAL, 160.7 s solve, max 0.36 s/call, 0 repairs |
| Generation / total pipeline | 192.0 s (7.8 papers/s) / 203.5 s; validation 7.9 s; verify 0.8 s; export 2.6 s |
| Independent validator | 29/29 checks passed (re-run from exported files: passed) |
| M1 gate / SQLite ingestion | **PENDING** — M1 code not in checkout |

## M1 allocation incompatibility
At 68bd00c `GhostPaperSystem.allocate()` shuffles all paper ids into triples, discarding the overlap-free
groups. Until changed, do not claim centre triples are overlap-free; measure real within-centre overlap with
`integration.allocation_overlap({centre: [3 ids]}, papers)`. Proposed fix: see `proposed_shared_changes.md`.

## SQLite procedure (after merging M1)
1. `.venv\Scripts\python -m backend.paper_engine.cli status` → all True.
2. In a temp dir: `connect(tmp/"t.sqlite3")`, `init_db(conn)`, build `GhostPaperSystem` per M1's tests, create DRAFT exam.
3. `integration.ingest(system, exam_id, bank, papers, report)`; assert rows 3000/1500/1, state GENERATED; reopen and re-check.
4. Complete `tests/paper_engine/test_sqlite_ingest.py` (currently skipped as PENDING). Verify the HTTP envelope of
   `POST /api/v1/exams/{exam}/papers:ingest` and its auth against `ingest_request.json` (provisional).

## Instructions
- **M1:** merge, run `cli generate`, confirm gate PASSED; consider the grouping fix; ingest via `GhostPaperSystem.ingest`.
- **M3:** use `restricted/forensic_index.json` (questions/stems, setter_portfolios, ordered papers, fingerprints, question_to_papers, exposure). Candidate-scope only; selected-paper scope comes from M1 assignments.
- **M4:** read `reports/analytics.json` + `fairness_report.json` (no protected content).

## Environment
Python 3.13.16 venv (code is 3.12-compatible). pandas 3.1.2 DLL blocked by Windows Application Control → `pip install "pandas>=2.2,<3"` in venv. One-off intermittent DLL block on first OR-Tools solve; a rerun succeeded.

## Limitations
Difficulties are synthetic prototype estimates from template complexity, not calibrated on responses. Questions are
original template-generated content (no external sources). Setters are simulated topic-specialist portfolios.
Full-scale tests take ~4 min per session.

## Milestone entry for docs/HANDOFF.md (copy)
M2-P1 · 2026-12-10 · Member 2 (Claude Code) · m2/paper-engine (uncommitted) · GhostForge complete: bank, CP-SAT generator,
verifier, validator, exports, CLI · files: backend/paper_engine/*, tests/paper_engine/*, docs/paper_engine/* ·
`.venv\Scripts\python -m pytest -q` · result: see progress.md · pending: M1 gate + SQLite ingestion after merging 68bd00c ·
next: merge M1, run `cli generate`, finish test_sqlite_ingest.py.
