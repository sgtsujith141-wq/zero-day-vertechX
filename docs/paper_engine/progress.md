# GhostForge progress (M2) — read this first each session

**Phase:** 1 complete except the parts that need M1's code (2026-12-10). Branch `m2/paper-engine` (renamed from feat/paper-engine; uncommitted).
**M1 68bd00c:** NOT in this checkout. The M1 gate, the SQLite ingestion and the M1 hash-helper check are skipped and marked PENDING.
Full details: `handoff.md`. Shared-file proposals: `proposed_shared_changes.md`. Contracts: `integration_contract.md`.

## Tests (`.venv/Scripts/python -m pytest -q`, 226 s)
52 passed, 31 skipped, 0 failed. Baseline was 34 passed, 28 skipped. M2 adds 18 passed and 3 PENDING skips
(M1 synthetic helper, M1 gate, SQLite ingest). `backend.schemas.export --check`: up to date.

## Checklist
| # | Item | Status |
|---|---|---|
| 1 | 3,000-question bank | VERIFIED |
| 2 | Difficulty b | VERIFIED (synthetic estimates) |
| 3 | Rasch E(θ) | VERIFIED |
| 4 | CP-SAT generation | VERIFIED |
| 5 | 1,500 candidates | VERIFIED |
| 6 | Support M1's 500 selection | IMPLEMENTED; verified on a synthetic selection only, not on real M1 assignments |
| 7 | Topic/mark/setter rules | VERIFIED |
| 8 | Spread ≤ 0.5 | VERIFIED (0.399 / 0.398 / 0.399) |
| 9 | Unique paper IDs | VERIFIED |
| 10 | Distinct combinations | VERIFIED |
| 11 | Randomised order | VERIFIED |
| 12 | Within-group overlap minimised | VERIFIED for proposed groups (0). M1's allocator does not preserve these groups yet |
| 13 | Cross-group overlap | VERIFIED (cross-group) / PENDING (actual cross-centre, needs M1 allocation) |
| 14 | Question/setter exposure | VERIFIED |
| 15 | Fingerprints + membership index | VERIFIED |
| 16 | Answer-free payloads | VERIFIED |
| 17 | Independent validator | VERIFIED (29/29 checks) |
| 18 | Performance metrics | VERIFIED |
| 19 | M1 JSON + SQLite ingestion | IMPLEMENTED BUT UNVERIFIED (envelope provisional; M1 code absent) |
| 20 | Tests + handoff | VERIFIED (shared matrix flip proposed, not applied) |

R03–R09: M2 acceptance tests pass. The shared matrix still says `pending` until the proposal is applied.

## Next
Merge M1 68bd00c, then: `cli status` → `cli generate` (gate) → finish `test_sqlite_ingest.py` → measure the real allocation overlap → apply the shared-file proposals.
