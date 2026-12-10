# Ghost Paper — Team Zero-Day (VertechX 14.0)

**Secure, resilient and traceable examination ecosystem**: fair paper generation, time-bound
threshold release (online and offline), verifiable assignment integrity, and leak attribution.

> **Branch:** everything — development, demonstration and deployment — runs from **`main`** (D052).
> `git clone … && cd vertex && git switch main && git pull --ff-only`.
>
> **Status:** integrated full-stack system (generation, threshold time-locked release online/offline, Merkle/on-chain
> integrity, leak forensics, six live workspaces). Product-completion work is in progress; see
> `docs/HANDOFF.md` for the exact state, `docs/FINAL_REPOSITORY_AUDIT.md` for the security audit and its
> unreviewed inventory, `docs/TESTING.md` for the R01–R28 matrix and `docs/DEPLOYMENT.md` for the LAN runbook.

## Quick start (native; verified)

```bash
python3.12 -m venv .venv && .venv/bin/pip install --prefer-binary -r backend/requirements-dev.txt
(cd blockchain && npm install && npx hardhat compile)   # optional: GhostChain tests + anchoring
.venv/bin/pytest -q                       # full suite incl. ~100 s 500-centre simulation
.venv/bin/pytest -q -m "not slow"         # fast suite
.venv/bin/python scripts/simulate_release.py --workdir data/sim --lead 60 [--chain-rpc http://127.0.0.1:8545]

# services (start the backend first: it creates data/central/{trust_anchors,api_tokens}.json)
.venv/bin/uvicorn backend.api.main:app                       # http://localhost:8000/health
.venv/bin/python -m time_service --port 8100 --data-dir data/time_service \
    --authority-public-file data/central/trust_anchors.json
(cd blockchain && npx hardhat node --port 8545)              # optional local chain
.venv/bin/python -m offline_client --help                    # keygen | verify | release | batch-release | serve
.venv/bin/python -m backend.schemas.export                   # after a contract change
```
`docker compose up --build` starts only the backend. Running the time service and chain in Docker
has not been verified.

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
