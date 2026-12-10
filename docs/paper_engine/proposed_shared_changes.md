# Proposed shared-file changes (M2) — apply manually / via M1 after review

Not applied: these files are shared (AGENTS.md §2). Apply only after M2 tests are green on the merged branch.

## tests/requirements_matrix.py
Flip status `"pending"` → `"implemented"` for R03, R04, R05, R06, R07, R08, R09
(test files exist: tests/paper_engine/test_bank.py, test_generation.py, test_fairness.py).

## docs/TESTING.md (matrix rows)
Change the last column of rows R03–R09 from `pending` to `implemented`. Keep in sync with the matrix
(`tests/test_requirements_traceability.py::test_matrix_in_sync_with_docs`).

## docs/TASKS.md — M2 section
| Synthetic 3,000-question bank generator (40×75, 10 topics, Rasch difficulties) | R03, R04 | done |
| `PaperGenerator` (OR-Tools) → 1,500 papers | R05–R07, R09 | done |
| `FairnessVerifier` (independent recomputation) | R08, R09 | done |
| `render()` → `DistributedPaper` without protected metadata | R25 | done (M2 side; R25 owner M1) |
| Isolated SQLite ingestion via `GhostPaperSystem.ingest` | — | pending M1 merge |

## docs/HANDOFF.md — append entry
See docs/paper_engine/handoff.md "Milestone entry" section (copy verbatim).

## M1 code change requested (not done by M2)
`GhostPaperSystem.allocate()` sorts + shuffles all candidate ids into triples, discarding GhostForge's
overlap-minimised groups. Proposal: accept an optional `groups: list[list[str]]` (from
`reports/candidate_groups.json`) and shuffle **which group goes to which centre** (secrets.SystemRandom)
instead of shuffling papers. Preserves blindness and gives 0 shared questions within each centre.
