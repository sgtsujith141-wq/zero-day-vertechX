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

## M2 (GhostForge) → M1
- Deliver `QuestionBank`, 1,500 `CandidatePaper` and a `FairnessReport` through
  `POST /api/v1/exams/{exam}/papers:ingest` (admin) or `GhostPaperSystem.ingest(...)`.
- M1's gate (`backend/integrity/paper_gate.py`, D023) re-validates: 3,000 questions / 10 topics /
  40 setters × 75; 90 questions per paper (9 per topic); ≤6 per setter; `paper_sha256` = SHA-256 of
  the comma-joined question ids; all papers distinct; an independent Rasch spread ≤0.5 at θ=−1,0,+1;
  a passing report that covers exactly these papers. A failure returns 422 with the list of failures.
- Passing the gate does **not** mark R03–R09 implemented. Those need M2's own tests.
- **Candidate groups (D036):** send `candidate_groups` (a list of 3-paper-id lists, one per centre) with the ingest body
  to keep optimised low-overlap triples together. M1 randomises which centre gets which group and the A/B/C labels.
  `POST …/allocation` returns `mode` and `intra_centre_overlap` (`max_overlap`, `mean_overlap`, `zero_overlap_pairs`).
- **R03–R09 status:** M2 changes these in `tests/requirements_matrix.py` **in the M2 branch**, together with the tests
  they point to. The traceability test fails any `implemented` entry whose test file is missing.

## M3 (leak intelligence) → M1
The full contract is in **`docs/FORENSIC_INTEGRATION.md`**: exact imports, signatures, examples and limitations.
- `make_investigator()` → `GhostTraceAdapter` is implemented; the `/leaks` HTTP route is still 501 pending M1 wiring.
- `load_ghostbrain(context)` / `make_ghostbrain(context=context)` returns M3's context-bound `ProductionGhostBrainService`. It consumes M1 investigator-authorized `ForensicInputs`, verified audit/release snapshots, the restricted `EvidencePort`, and append-only `IncidentStore`. Synthetic providers and local GhostBrain storage are rejected for production contexts.
- Production analysis requires a trusted investigator `Actor` and original, exam-scoped evidence ID. M1's future route must ensure the parsed `LeakSubmission` came from the exact request body stored as that evidence; the `EvidencePort` deliberately does not expose original bytes to GhostBrain.
- M1 HTTP routes for incidents, analysis, recommendations, and reviews remain pending. Route handlers must derive the actor from authenticated M1 authorization, apply exam-scope checks, and keep confidential hypotheses/evidence central-only.
- Token issuance alone is not release confirmation. Timing is post-release only when M1 reports a verified `PACKAGE_DECRYPTED` record; offline events remain uncertain until synchronized. Assignment exposure is advisory pending signed-assignment verification.
- Recommendations are human-authorized and unexecuted. Heuristic attribution scores are uncalibrated and never establish individual guilt. An additive shared `score_kind`/calibration note is proposed for M1/M3 review; no shared schema has been changed.

Illustrative frontend view model for **synthetic demo data only** (not an API response contract):
```json
{
  "data_source": "SYNTHETIC",
  "ranked_hypotheses": [
    {
      "score_kind": "heuristic",
      "calibration_status": "uncalibrated",
      "individual_guilt_established": false
    }
  ],
  "release_status": "unknown_pending_verification",
  "recommendation_status": "proposed",
  "execution_status": "not_executed"
}
```
The UI must label generated data as synthetic, avoid probability language for heuristic scores, and render unavailable/pending evidence as uncertainty rather than tampering or confirmation.

## Frontend (M4)
- Generate TypeScript types from `backend/schemas/json/*.v1.json` (schema 1.1.0).
- The live API is listed in `docs/API_CONTRACTS.md`. Public dashboard: `/api/v1/exams/{exam}/dashboard`,
  `/readiness`, `/compliance`. Role tokens are in `data/central/api_tokens.json` after the first start.
- Show `data_source` (SYNTHETIC) prominently. Compliance statuses are `pass` / `fail` / `pending`
  from live data; do not restyle `pending` as passed.
- R28 stays pending until the frontend shows every requirement from `/compliance` and the
  acceptance test is in place.
- API base: `http://localhost:8000`; CORS allows `http://localhost:5173`.

## Contract change procedure
1. Propose in `docs/DECISIONS.md` and ping M1.
2. M1 edits `backend/schemas/models.py` (bump `SCHEMA_VERSION` if breaking), runs
   `python -m backend.schemas.export`, updates `docs/API_CONTRACTS.md`, commits.
3. Everyone rebases; `pytest` confirms fixtures/schemas are in sync.

## Branch and merge flow
- Branch: `m1/...`, `m2/...`, `m3/...`, `m4/...`. Rebase on `main` before merge.
- Merge to `main` only with `pytest` green (pending requirements may skip; nothing may fail).

## Service topology
See `docs/ARCHITECTURE.md` §8. Ports: backend 8000, time_service 8100, Hardhat 8545,
frontend 5173. The time service and Hardhat run natively, and both have been verified that way.
`docker-compose.yml` still runs only the backend; the other services have not been verified in Docker.
