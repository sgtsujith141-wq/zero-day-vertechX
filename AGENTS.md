# AGENTS.md — rules for every contributor and coding agent

Applies to humans and to Claude, Codex, OpenCode or any other agent.

## 1. Recover state before touching anything

```bash
git fetch --all && git status && git log --oneline -15
cat docs/HANDOFF.md docs/TASKS.md docs/DECISIONS.md
pytest -q
```

Do not start work until you know: current branch, uncommitted changes, last milestone in
`docs/HANDOFF.md`, and which tests pass / skip / fail.

## 2. Ownership — no unauthorized edits

| Member | Owns (may edit) |
|---|---|
| M1 — core/security | `backend/core`, `backend/api`, `backend/schemas`, `backend/security`, `backend/release`, `backend/integrity`, `offline_client`, `time_service`, `blockchain`, `docker-compose.yml`, `backend/requirements*.txt` |
| M2 — paper engine | `backend/paper_engine`, `tests/paper_engine` |
| M3 — leak intelligence | `backend/leak_intelligence`, `tests/leak_intelligence` |
| M4 — frontend | `frontend` |

- Never modify another member's directory. Open an issue or note in `docs/HANDOFF.md` instead.
- `docs/*` is shared: append to your section; don't rewrite others' entries.
- **Contract changes** (`backend/schemas/*`, `backend/core/interfaces.py`) go through M1:
  propose in `docs/DECISIONS.md`, bump `SCHEMA_VERSION` if breaking, run
  `python -m backend.schemas.export`, notify all members.

## 3. Engineering rules

- **`main` is the single source of truth** (D052). `git pull --ff-only origin main` before starting; make
  meaningful incremental commits on `main`; run the relevant regression tests (backend `pytest`, and for frontend
  changes `npm run lint && npm run typecheck && npm test && npm run build` in `frontend/`) before every push;
  push verified changes directly to `origin/main`. Do not create feature branches unless asked. Existing
  `m<N>/*` branches and the `baseline/*` tag are kept as recovery points — never delete them.
- If a change fails validation, fix it before publishing; never push a red `main`.
- Never `git reset --hard`, `git clean`, force-push (any branch), rewrite published history, or overwrite
  uncommitted work.
- Never commit secrets, keys, `.env`, real exam data or `data/`.
- Cryptography: established libraries only (`cryptography`, `pycryptodome`). Do not invent
  algorithms or modes. Use `backend/schemas/canonical.py` for anything hashed or signed.
- Only shared models from `backend/schemas` cross module boundaries.
- Deterministic given a seed (reproducible demos).

## 4. Honesty rules

- Never claim functionality works unless a committed test demonstrates it.
- A requirement moves from `pending` to `implemented` in `tests/requirements_matrix.py` **and**
  `docs/TESTING.md` only when its listed test exists and passes. Skipped ≠ passed.
- Design targets (e.g. "99-byte token") must be labelled as targets until measured.

## 5. Milestone handoff (mandatory)

At every milestone append to `docs/HANDOFF.md`:
date/time · author/agent · branch + commit · what changed · files modified · test command ·
test result (pass/skip/fail counts) · incomplete work · blockers · **exact next action**.
