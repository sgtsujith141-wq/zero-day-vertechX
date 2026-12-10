# frontend — Owner: Member 4

**Status: not started.** Only Member 4 edits this directory. Stack: React + TypeScript + Tailwind (Vite).

Contracts to build against:
- JSON Schemas: `backend/schemas/json/*.v1.json` (generate TS types, e.g. `json-schema-to-typescript`).
- Example payloads: `tests/fixtures/*.json` — use these as mocks until endpoints exist.
- Live API: `GET /health`, `GET /api/v1/schemas`, `GET /api/v1/schemas/{name}` (implemented).
  Planned endpoints are in `docs/API_CONTRACTS.md`.
- Dev origin allowed by CORS: `http://localhost:5173`.
- Never display CENTRAL-ONLY data on centre-facing views (docs/THREAT_MODEL.md §2).
