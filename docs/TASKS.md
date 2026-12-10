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

## Phase 2 — M1: security core
| Task | Req | Status |
|---|---|---|
| Ed25519 key management (central, trustees, centres) — demo keys in `data/keys` | R26 | todo |
| Time service: per-T X25519 epoch keys, commitment + reveal-after-T API (separate process) | R13, R27 | todo |
| `PackageEncryptor` per D008 (AES-256-GCM, HKDF, X25519) | R12, R13, R16 | todo |
| Shamir 3-of-5 split/combine + share commitments | R11 | todo |
| Trustee approval service + quorum | R11 | todo |
| Online + offline release; token issue/verify; ≤200 B measured | R14, R15, R16 | todo |
| Blind selection + freeze + Merkle commitment + proofs | R10, R17 | todo |
| Audit hash chain | R18 | todo |

## Phase 3 — M1: integration
| Task | Req | Status |
|---|---|---|
| Offline client CLI | R15 | todo |
| Solidity anchor contract + local chain in compose | R17 | todo |
| Wire M2/M3 implementations into API endpoints | — | todo |
| Dashboard + compliance endpoints | R28 | todo |
| 500-centre end-to-end scale test | R01, R02 | todo |

## M2 — Paper engine
| Task | Req | Status |
|---|---|---|
| Synthetic 3,000-question bank generator (40×75, 10 topics, Rasch difficulties) | R03, R04 | todo |
| `PaperGenerator` (OR-Tools) → 1,500 papers | R05–R07, R09 | todo |
| `FairnessVerifier` (independent recomputation) | R08, R09 | todo |
| `render()` → `DistributedPaper` without protected metadata | R25 | todo |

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
