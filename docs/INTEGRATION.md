# Integration guide

## How modules plug in
1. Implement the Protocol from `backend/core/interfaces.py` inside your own package, e.g.
   `backend/paper_engine/generator.py: class CpSatPaperGenerator`.
2. Accept and return only models from `backend/schemas/models.py`.
3. Expose a zero-argument factory in your package `__init__.py`, e.g.
   `def make_paper_generator() -> PaperGenerator`, `make_fairness_verifier()`, `make_investigator()`.
4. Prove conformance in your tests: `assert isinstance(make_paper_generator(), PaperGenerator)`
   (Protocols are `runtime_checkable`), plus your requirement tests.
5. M1 imports the factory in `backend/api` and adds the endpoints in `docs/API_CONTRACTS.md`.

## Frontend (M4)
- Generate TypeScript types from `backend/schemas/json/*.v1.json`.
- Mock with `tests/fixtures/*.json` until the planned endpoints exist; keep fixture-backed and live
  modes switchable via an env flag (e.g. `VITE_USE_FIXTURES=1`).
- API base: `http://localhost:8000`; CORS allows `http://localhost:5173`.

## Contract change procedure
1. Propose in `docs/DECISIONS.md` and ping M1.
2. M1 edits `backend/schemas/models.py` (bump `SCHEMA_VERSION` if breaking), runs
   `python -m backend.schemas.export`, updates `docs/API_CONTRACTS.md`, commits.
3. Everyone rebases; `pytest` confirms fixtures/schemas are in sync.

## Branch and merge flow
- Branch: `m1/...`, `m2/...`, `m3/...`, `m4/...`. Rebase on `main` before merge.
- Merge to `main` only with `pytest` green (pending requirements may skip; nothing may fail).

## Service topology (target)
| Service | Port | Phase |
|---|---|---|
| backend (FastAPI) | 8000 | 1 (running) |
| time_service | 8100 | 2 |
| local chain (e.g. Anvil/Hardhat node) | 8545 | 3 |
| frontend (Vite) | 5173 | M4 |
