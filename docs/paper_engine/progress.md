# GhostForge progress (M2) — read this first each session

**Phase:** 1 complete and integrated (2026-12-10). Branch `m2/paper-engine`: 4df4983 (M2) + 0e5022b (merge of M1 68bd00c).
Uncommitted follow-ups: real ingest envelope, SQLite/allocation/selection test, docs.
Full details: `handoff.md`. Shared-file proposals: `proposed_shared_changes.md`. Contracts: `integration_contract.md`.

## Tests
- M2 (`pytest tests/paper_engine`): 21 passed, 0 skipped (~6 min). This includes the real M1 gate, the M1 hash helper and the isolated SQLite flow.
- Full repo: 201 passed, 21 skipped, 1 failed. The failure is M1's `test_simulation.py::test_adversarial`, a timing
  check ("provisioning overran T"). It passes alone: `tests/integration/test_simulation.py` gave 6 passed. Skips are R03–R09 (shared matrix not flipped yet) and M3 pending.
- venv needs M1's new dependencies: `pip install -r backend/requirements-dev.txt -c constraints` with `pandas<3` (web3 7.16, segno 1.6.6).
- `backend.schemas.export --check`: up to date. `cli generate`: validator passed, M1 gate PASSED, 326 s total.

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
| 12 | Within-group overlap minimised | VERIFIED for proposed groups (0). M1's allocator still reshuffles them (fix proposed) |
| 13 | Cross-group / actual cross-centre overlap | VERIFIED (actual within-centre mean 2.64, max 8; cross-centre mean 2.64, max 13) |
| 14 | Question/setter exposure | VERIFIED |
| 15 | Fingerprints + membership index | VERIFIED |
| 16 | Answer-free payloads | VERIFIED |
| 17 | Independent validator | VERIFIED (29/29 checks) |
| 18 | Performance metrics | VERIFIED |
| 19 | M1 JSON + SQLite ingestion | VERIFIED (isolated temp DB: 3000/1500/1, GENERATED, reopen). HTTP route not called |
| 20 | Tests + handoff | VERIFIED (shared matrix flip proposed, not applied) |

R03–R09: M2 acceptance tests pass. The shared matrix still says `pending` until the proposal is applied.

## Next
M1 adopts the grouping fix · team applies `proposed_shared_changes.md` (R03–R09 → implemented) · M3 consumes `forensic_index.json`.
