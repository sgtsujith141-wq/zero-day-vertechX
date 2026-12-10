# Handoff log

Newest entry first. Every milestone appends an entry (see `AGENTS.md` §5).

---

## M1-P2 — Cryptographic security core · 2026-12-10 · Member 1 (agent: Claude Code, Opus 5.5)

**Branch:** `m1/security-release-integrity` (from `main` @ `9c89fa3`). Commit: "Phase 2: cryptographic security core".

**Implemented**
- `backend/security/primitives.py` — AES-256-GCM, X25519 (low-order rejection), HKDF-SHA256, Ed25519 with domain
  separation, length-prefixed SHA-256 commitments, PyCryptodome Shamir 3-of-5, sealing, strict Base64.
- `backend/security/keystore.py` — per-identity 0600 key files.
- `backend/security/package.py` — D008 provisioning (`provision_package`), verification, token assembly and
  authenticated decryption (`decrypt_package`, `decrypt_with_token`). See D015.
- `backend/release/trustee.py` — five independent trustees, sealed share storage, signed approvals bound to
  exam/root/T, coordinator-authenticated, approval- and Merkle-gated share release (D017).
- `backend/integrity/merkle.py` — domain-separated Merkle tree + proofs (used by trustees; full GhostLedger in Phase 4).
- `time_service/` — separate FastAPI process (`python -m time_service`), own storage + Ed25519 identity, immutable
  epochs, signed publish/reveal, own clock; `client.py` verifies against pinned key and fails closed (D016).
- Contract v1.1.0 (D014), matrix rendered from `tests/requirements_matrix.py` (`python -m tests.render_matrix`).

**Tests:** `.venv/bin/pytest -q` → 97 passed, 21 skipped, 0 failed. Requirements now implemented: R11, R12, R13,
R16, R25, R26, R27.

**Next:** Phase 3 — selection, lifecycle, signed Merkle freeze, online/offline release, local exam server, 500-centre simulation.

---

## M1-P1 — Foundation and shared contracts · 2026-12-10 · Member 1 (agent: Claude Code, Opus 5.5)

**Branch / commit:** `main` — "Phase 1: foundation and shared contracts" (initial commit).

**Starting state discovered:** local `/Users/apex/Projects/vertex` empty, not a git repo; remote
`sgtsujith141-wq/zero-day-vertechX` empty (no branches). Nothing to preserve.

**What changed**
- Directory structure per approved architecture; teammate dirs contain only `README.md`
  (+ `__init__.py` for backend packages) — no teammate code.
- Shared contracts v1.0.0 (`backend/schemas/models.py`): 17 models incl. the 11 required.
  Generated JSON Schemas (`backend/schemas/json/*.v1.json`) and synthetic fixtures
  (`tests/fixtures/*.json`) via `python -m backend.schemas.export`.
- Interfaces (`backend/core/interfaces.py`) for all 11 required services + `TimeReleaseService`, `AuditLog`.
- FastAPI app: `/health`, `/api/v1/schemas`, `/api/v1/schemas/{name}`. SQLite migrations
  (`schema_meta`, `audit_events`). Settings via `GHOST_*` env vars.
- Token byte-layout codec (`backend/schemas/token_codec.py`) — **layout only, no crypto**.
- Canonical JSON hashing helper (`backend/schemas/canonical.py`).
- Docs: README, AGENTS, CLAUDE, and all 12 `docs/*.md`. Dockerfile + docker-compose (backend only).

**Test command:** `.venv/bin/pytest -q` and `.venv/bin/python -m backend.schemas.export --check`
**Result:** 34 passed, 28 skipped (R01–R28 all pending), 0 failed. Generated files up to date.
Live smoke test: `uvicorn` → `GET /health` returned `{"status":"ok",...,"db_migration":1}`.

**Not verified:** `docker compose up` — Docker is not installed on this machine.

**Incomplete (by design, Phase 1 scope):** no paper generation, fairness, selection, encryption,
Shamir, trustee approvals, time service, release, offline client, Merkle/audit, blockchain,
forensics, dashboard or compliance logic. All requirements pending.

**Blockers**
1. Team review of contracts and the proposed key schedule (D008) is required before Phase 2 crypto.
2. Environment note: on this Mac (x86_64 Python 3.12) plain `pip install` tried to build
   `cryptography` from source and failed; `pip install --prefer-binary` works (docs updated).

**Exact next actions**
- **M1:** after review sign-off on D008, implement `backend/security` (keys, HKDF/AES-GCM package
  encryption, Shamir 3-of-5 + commitments) and `time_service` with tests R11–R13, R16, R26, R27.
- **M2:** create `tests/paper_engine/`, build the synthetic bank (R03, R04), then `PaperGenerator`
  + `FairnessVerifier` in `backend/paper_engine/` against `backend/core/interfaces.py`.
- **M3:** create `tests/leak_intelligence/` with a leak simulator using `tests/fixtures/question.json`
  format, then `ForensicInvestigator` producing `LeakReport`.
- **M4:** scaffold Vite+React+TS+Tailwind in `frontend/`, generate TS types from
  `backend/schemas/json/`, build views on `tests/fixtures/*.json`.
