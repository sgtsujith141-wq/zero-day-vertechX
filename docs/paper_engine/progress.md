# GhostForge progress (M2) — read this first each session

**Phase:** 1 complete and integrated (2026-12-10). Branch `m2/paper-engine`: 4df4983 (M2) + 0e5022b (merge of M1 68bd00c).
Includes M1 d622dd9 (candidate_groups preserved in allocation).
Full details: `handoff.md`. Shared-file proposals: `proposed_shared_changes.md`. Contracts: `integration_contract.md`.

## Tests (latest evidence; stopped early at the user's request, no further runs)
- **Verified:** `pytest tests/paper_engine` gave 22 passed, 0 failed (191 s), on HEAD cacf5ca plus the candidate_groups adapter and test changes,
  **before** the generator time-limit change below. This covers service-level and HTTP ingestion of the real GhostForge
  payload, all 500 groups preserved, within-centre overlap 0, and the M1 gate passing.
- **Full repo (before the time-limit change):** 265 passed, 21 skipped, 2 failed, 9 errors (760 s).
  - 9 errors (M2): every test that uses the full-scale fixture failed with `GenerationError: P0817: no feasible paper`.
    The cause is the 10 s **wall-clock** CP-SAT limit, which made solves load-dependent under the 12-minute full-suite run.
    The same seed passes when run alone (22 passed above, plus `cli generate`).
  - 2 failed (M1, Windows platform): `tests/forensics/test_vault.py::test_no_plaintext_or_key_in_db_or_blob` and
    `tests/release/test_local_server.py::test_operator_functions_require_operator_token` both assert POSIX modes
    (`st_mode & 0o77 == 0`), which Windows cannot satisfy (st_mode 33206). Not M2 code.
- **UNVERIFIED:** fix in `generator.py`: `time_limit_s` default changed from 10 s to 600 s (a safety net only). The cut-off is now
  `max_deterministic_time=0.5` alone, which keeps solves reproducible and independent of load. The full-suite rerun that would
  confirm this was stopped by the user. Re-verify with `.venv\Scripts\python -m pytest tests/paper_engine -q`.
- venv: pypdf 7.3.1, web3, segno installed from M1's requirements (pandas<3 constraint kept). Schema export check: up to date.

## Checklist
| # | Item | Status |
|---|---|---|
| 1 | 3,000-question bank | VERIFIED |
| 2 | Difficulty b | VERIFIED (synthetic estimates) |
| 3 | Rasch E(θ) | VERIFIED |
| 4 | CP-SAT generation | VERIFIED |
| 5 | 1,500 candidates | VERIFIED |
| 6 | Support M1's 500 selection | VERIFIED on M1's real allocate + finalize_selection (isolated test exam) |
| 7 | Topic/mark/setter rules | VERIFIED |
| 8 | Spread ≤ 0.5 | VERIFIED (0.399 / 0.398 / 0.399) |
| 9 | Unique paper IDs | VERIFIED |
| 10 | Distinct combinations | VERIFIED |
| 11 | Randomised order | VERIFIED |
| 12 | Within-centre overlap minimised | VERIFIED: actual M1 allocation keeps all 500 groups, max overlap 0 |
| 13 | Actual cross-centre overlap | VERIFIED (mean 2.65, max 13) |
| 14 | Question/setter exposure | VERIFIED |
| 15 | Fingerprints + membership index | VERIFIED |
| 16 | Answer-free payloads | VERIFIED |
| 17 | Independent validator | VERIFIED (29/29 checks) |
| 18 | Performance metrics | VERIFIED |
| 19 | M1 JSON + SQLite + HTTP ingestion | VERIFIED (temp DB: 3000/1500/1, GENERATED, reopen; HTTP 200 with admin token) |
| 20 | Tests + handoff | VERIFIED (shared matrix flip proposed, not applied) |

R03–R09: M2 acceptance tests pass. The shared matrix still says `pending` until the proposal is applied.

## Next
team applies `proposed_shared_changes.md` (R03–R09 → implemented) · M3 consumes `forensic_index.json`.
