# CLAUDE.md

Follow `AGENTS.md` in full — it is the single source of rules for all agents. Summary:

0. **Branch policy (D052):** work directly on `main` (`git pull --ff-only origin main` first); push verified
   commits to `origin/main`; never force-push; keep old branches as recovery points.
1. **First**, recover state: `git status`, `git log --oneline -15`, read `docs/HANDOFF.md`,
   `docs/TASKS.md`, `docs/DECISIONS.md`, run `pytest -q`.
2. Edit only directories owned by the member you are working for (ownership table in `AGENTS.md`).
3. Shared contracts: `backend/schemas/models.py`, `backend/core/interfaces.py`. After any change:
   `python -m backend.schemas.export` and `pytest`.
4. Never claim unimplemented work functions; pending requirements stay skipped, not passed.
5. Append a milestone entry to `docs/HANDOFF.md` before finishing.

Commands:
- Setup: `python3.12 -m venv .venv && .venv/bin/pip install --prefer-binary -r backend/requirements-dev.txt`
- Tests: `.venv/bin/pytest`
- API: `.venv/bin/uvicorn backend.api.main:app --reload`
- Regenerate schemas/fixtures: `.venv/bin/python -m backend.schemas.export`
