# Tasks

Status: `todo` · `doing` · `review` · `done`. Owners update only their own rows.

## Phase 1 — Foundation (M1)
| Task | Status |
|---|---|
| Repo structure, docs, agent protocol | done |
| Shared Pydantic contracts v1.0.0 + JSON Schemas + fixtures | done |
| Module interfaces | done |
| FastAPI `/health`, schema endpoints, SQLite init, config | done |
| Token byte-layout codec | done |
| Traceability matrix R01–R28 (all pending) | done |
| **Team review of contracts + D008 key schedule** | **todo — blocks Phase 2 crypto** |

## Phase 2 — M1: security core (done, `7d9dfe7`)
| Task | Req | Status |
|---|---|---|
| Ed25519/X25519 key management (central, trustees, centres generate their own) | R26 | done |
| Time service: separate process, per-T epoch keys, signed reveal after T, fail-closed client | R13, R27 | done |
| Package encryption per D008/D015 (AES-256-GCM, HKDF, X25519, signed manifest) | R12, R13, R16 | done |
| Shamir 3-of-5 + share commitments; five trustees with own stores and approval policy | R11 | done |

## Phase 3 — M1: release (done, `a106ff9`)
| Task | Req | Status |
|---|---|---|
| Lifecycle, allocation, blind A/B/C selection, fallback, signed Merkle freeze | R10, R17 | done |
| Online release (centre-signed, idempotent, all gates) | R12, R16 | done |
| Offline 99 B / 132 B token, QR/SMS/manual, offline client without network | R14, R15 | done |
| Local exam server (sessions, shuffling, no-store, recovery, sync) | R15 | done |
| 500-centre simulation (400 online / 100 offline) | R01, R02 | done (synthetic papers) |

## Phase 4 — M1: ledger + audit (done)
| Task | Req | Status |
|---|---|---|
| GhostLedger.sol + Hardhat + web3 adapter; real txs; reverts tested | R17 | done |
| Signed hash-chained audit, sync, conflicts, checkpoints anchored on chain | R18 | done |
| /api/v1 with role separation; compliance from live data | R28 (backend half) | done; R28 pending M4 |

## Phase 5 — integration (next)
| Task | Owner | Status |
|---|---|---|
| Merge M2 `m2/paper-engine` (d462751); real GhostForge export ingested over live HTTP with groups; 500-centre simulation on GhostForge data (`m1/phase5-integration`) | M1 + M2 | done |
| Wire `make_paper_generator()` / `make_fairness_verifier()` → `papers:generate` endpoint (offline CLI export path works today) | M1 + M2 | todo |
| Windows-safe secret files (D038); factory tests unavailable/available (D039); simulation lead verified (D037) | M1 | done |
| Forensic infrastructure for M3: pypdf intake, release evidence, verified audit snapshots, evidence vault, incident store, adapters (`m1/forensic-integration`) | M1 | done |
| Wire `make_investigator()` → `/leaks` (adapter ready; returns 501 until M3 merges) | M1 + M3 | blocked on M3 branch |
| Wire `make_ghostbrain()`; finalise GhostBrain routes (currently 501) | M1 + M3 | blocked on M3 interface |
| Review M3 tests against R19–R24 acceptance (boundaries, measured edit/decoy %, no forced attribution, honest uncertainty) | M1 | deferred until M3 branch available |
| Agree `LeakReport.score_kind` (heuristic vs calibrated) additive v1.2.0 | M1 + M3 | proposed |
| Frontend against live API; R28 acceptance test | M1 + M4 | todo |
| Docker compose with time_service + hardhat services (verify, not assumed) | M1 | todo |

## M2 — Paper engine
| Task | Req | Status |
|---|---|---|
| Synthetic 3,000-question bank generator (40×75, 10 topics, Rasch difficulties) | R03, R04 | done (M2, verified on merged branch) |
| `PaperGenerator` (OR-Tools) → 1,500 papers | R05–R07, R09 | done (M2, verified on merged branch) |
| `FairnessVerifier` (independent recomputation) | R08, R09 | done (M2, verified on merged branch) |
| `render()` → `DistributedPaper` without protected metadata | R25 | done (M2 `test_render_is_answer_free`) |

## M3 — Leak intelligence
| Task | Req | Status |
|---|---|---|
| Leak simulator (partial, edited ≤10%, decoys ≤20%, setter-memory, mixed ≤3) | R19–R23 | todo |
| Item matching (RapidFuzz) + decoy detection | R19–R21 | todo |
| Attribution with posteriors + credible intervals | R22–R24 | todo |

## M4 — Frontend
| Task | Req | Status |
|---|---|---|
| Vite + React + TS + Tailwind scaffold; TS types from JSON Schemas | — | todo |
| Views on fixtures: fairness, assignments, trustee approvals, release (online/offline token), audit, leak report, compliance | R28 | todo |
| Switch views from fixtures to live API as endpoints land | R28 | todo |
