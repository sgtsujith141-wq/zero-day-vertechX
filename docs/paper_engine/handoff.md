# GhostForge (M2) handoff

Branch `m2/paper-engine`: M2 commit 4df4983 + merge of M1 `m1/security-release-integrity` @ 68bd00c (commit 0e5022b).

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
| M1 gate (`validate_papers`) | PASSED on all 1,500 (gate spreads 0.3990 / 0.3980 / 0.3987) |
| Isolated SQLite ingest (temp DB, M1 harness, 500 centres) | 3000 questions / 1500 papers / 1 report, state GENERATED, re-read after reopen; production DB untouched |
| ACTUAL M1 allocation with `candidate_groups` (d622dd9, `mode=precomputed_groups`) | 500/500 GhostForge groups intact; within-centre overlap mean 0, max 0 (1,500 pairs); cross-centre mean 2.65, max 13 |
| Actual HTTP ingestion (`POST …/papers:ingest`, admin token, temp DB) | 200; 1,500 papers through M1 gate, 500 groups; unauthenticated request rejected |
| ACTUAL 500 selected papers (M1 fallback selection, test exam) | valid; spreads 0.3942 / 0.3967 / 0.3987; overlap mean 2.64, max 12 |

## Allocation groups (resolved by M1 d622dd9, D036)
Pass `candidate_groups=gen.last_groups` to `integration.ingest(...)`; the HTTP body from `ingest_request(...)` includes it.
M1 then keeps each triple at one centre (which centre and A/B/C labels stay random). Verified in
`tests/paper_engine/test_sqlite_ingest.py` (service + HTTP). Without groups M1 falls back to `mode=random`.

## SQLite procedure (verified)
`tests/paper_engine/test_sqlite_ingest.py`: M1 `tests/harness.build(tmp, 500, 100)` → `create_exam(exam, T)` (DRAFT) →
`integration.ingest(system, exam, bank, papers, report, candidate_groups=groups)` (= `GhostPaperSystem.ingest`, runs M1 gate) → `allocate` →
`finalize_selection` → `validate_selection(real CentreAssignments)` → close + `connect()` reopen → row counts + model round-trip.
HTTP: `POST /api/v1/exams/{exam_id}/papers:ingest`, role `admin`, body = `restricted/ingest_request.json`
(`{"bank": [...], "papers": [...], "fairness_report": {...}, "candidate_groups": [[3 ids] x 500]}`, M1 `IngestIn`).

## Instructions
- **M1:** replace `synthetic_papers`/`synthetic_fairness_report` inputs with `cli generate` outputs (or call `integration.ingest`); grouping is now preserved (d622dd9).
- **M3:** use `restricted/forensic_index.json` (questions/stems, setter_portfolios, ordered papers, fingerprints, question_to_papers, exposure). Candidate-scope only; selected-paper scope comes from M1 assignments.
- **M4:** read `reports/analytics.json` + `fairness_report.json` (no protected content).

## Environment
Python 3.13.16 venv (code is 3.12-compatible). pandas 3.1.2 DLL blocked by Windows Application Control → `pip install "pandas>=2.2,<3"` in venv. One-off intermittent DLL block on first OR-Tools solve; a rerun succeeded.

## Limitations
Difficulties are synthetic prototype estimates from template complexity, not calibrated on responses. Questions are
original template-generated content (no external sources). Setters are simulated topic-specialist portfolios.
Full-scale M2 tests take ~6 min per session (generation + 500-centre SQLite flow).

## Milestone entry for docs/HANDOFF.md (copy)
M2-P1 · 2026-12-10 · Member 2 (Claude Code) · m2/paper-engine (uncommitted) · GhostForge complete: bank, CP-SAT generator,
verifier, validator, exports, CLI · files: backend/paper_engine/*, tests/paper_engine/*, docs/paper_engine/* ·
`.venv\Scripts\python -m pytest -q` · result: see progress.md · pending: M1 gate + SQLite ingestion after merging 68bd00c ·
next: merge M1, run `cli generate`, finish test_sqlite_ingest.py.

## Handoff to Sujith (M1 integration lead)
- Branch `m2/paper-engine` (contains M1 d622dd9). M2 changed only `backend/paper_engine/`, `tests/paper_engine/`, `docs/paper_engine/`.
- Ingest with groups: `integration.ingest(system, exam, bank, papers, report, candidate_groups=gen.last_groups)`, or the HTTP body
  `restricted/ingest_request.json` (now includes `candidate_groups`).
- Verified (M2 suite, 22 passed): real HTTP ingestion (200 with admin token, 401/403 without); 1,500 papers pass `validate_papers`;
  500/500 groups intact (`mode=precomputed_groups`); within-centre overlap max 0; spreads 0.3990 / 0.3980 / 0.3987.
  Actual 500-paper selection gave 0.3942 / 0.3967 / 0.3987.
- R03–R09: M2 acceptance tests pass. The shared matrix is still `pending`; flip it per `proposed_shared_changes.md` (M1-owned files).
- **Unverified:** the generator wall-clock limit fix (see progress.md). Run the M2 suite once on your machine before merging.
- Windows: two M1 POSIX-permission tests fail on Windows (see progress.md). Please decide on a platform-aware assertion.
- Not done by M2: consolidation into `m1/phase5-m3-integration` and the M3 takeover (outside M2 ownership).
