# Ghost Paper — Team Zero-Day (VertechX 14.0)

**Secure, resilient and traceable examination ecosystem**: fair paper generation, time-bound
threshold release (online and offline), verifiable assignment integrity, and leak attribution.

> **Status: Phase 1 — foundation and shared contracts only.** No paper generation, cryptography,
> release, integrity or forensic functionality is implemented yet. See `docs/HANDOFF.md` for the
> exact current state and `docs/TESTING.md` for the requirement traceability matrix
> (all 28 requirements are currently **pending**).

## Quick start

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install --prefer-binary -r backend/requirements-dev.txt
pytest                                    # foundation tests; requirement tests are skipped (pending)
uvicorn backend.api.main:app --reload     # http://localhost:8000/health
python -m backend.schemas.export          # regenerate JSON Schemas + fixtures after a contract change
docker compose up --build                 # backend only (Phase 1)
```

## Repository layout

| Path | Owner | Purpose |
|---|---|---|
| `backend/core` | M1 | config, SQLite, module interfaces (`interfaces.py`) |
| `backend/api` | M1 | FastAPI app |
| `backend/schemas` | M1 | shared versioned Pydantic contracts, JSON Schemas, token codec |
| `backend/paper_engine` | M2 | paper generation + fairness verification |
| `backend/leak_intelligence` | M3 | forensic leak investigation |
| `backend/security` | M1 | encryption, key derivation, signatures |
| `backend/release` | M1 | trustee approvals, online/offline release |
| `backend/integrity` | M1 | blind selection, Merkle commitments, audit chain |
| `frontend` | M4 | React + TypeScript + Tailwind dashboard |
| `offline_client` | M1 | local exam-server decryption tool |
| `time_service` | M1 | independent time-release service |
| `blockchain` | M1 | local Solidity anchoring contract |
| `tests` | all | each member owns `tests/<their_module>/` |
| `docs` | all | specs, contracts, threat model, handoff |

## Read before contributing

1. `AGENTS.md` — rules for humans and coding agents (Claude, Codex, OpenCode).
2. `docs/HANDOFF.md` — current state and next actions.
3. `docs/API_CONTRACTS.md` — the shared contracts you build against.

All data in this repository is synthetic. No real examination content or secrets.
