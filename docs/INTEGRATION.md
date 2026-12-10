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
- `make_investigator()` → `GhostTraceAdapter` is implemented. The authenticated `/api/v1/exams/{exam}/leaks` route now invokes `investigate_forensic_details(leak, inputs)` when available, validates report scope, encrypts the central-only evidence bundle in M1's vault, and returns only its evidence ID.
- `load_ghostbrain(context)` / `make_ghostbrain(context=context)` returns M3's context-bound `ProductionGhostBrainService`. It consumes M1 investigator-authorized `ForensicInputs`, verified audit/release snapshots, the restricted `EvidencePort`, and append-only `IncidentStore`. Synthetic providers and local GhostBrain storage are rejected for production contexts.
- Production analysis requires a trusted investigator `Actor` and an original, exam-scoped evidence ID. The GhostBrain HTTP routes (D047) parse the `LeakSubmission` from the exact stored evidence bytes (hash re-checked), so the analysed submission cannot differ from the evidence. The `EvidencePort` deliberately does not expose original bytes to GhostBrain.
- M1 HTTP routes for GhostBrain are **live** (D047, `backend/forensics/ghostbrain_api.py`): incidents, correlate (analysis), security-events, timeline, assessments, hypotheses, recommendations, reviews. Actor/CallerContext come only from the bearer role; exam scope and incident-scoped grants are enforced; admin views are redacted. 501 only if M3 is absent, 503 on a failed production dependency.
- Token issuance alone is not release confirmation. Timing is post-release only when M1 reports a verified `PACKAGE_DECRYPTED` record; offline events remain uncertain until synchronized. M1 `ForensicInputs` now carries signed assignment verification. A valid signature/root/proof supports frozen-assignment integrity only; it does not prove distribution, release, decryption, or disclosure. Missing or invalid verification is not by itself proof of tampering.
- GhostResponse remains unavailable for production and its defaults fail closed. Recovery recommendations require both a trusted complete assignment-state verifier and a global `FairnessVerifier` report covering the entire proposed exam assignment set. Frozen assignments are never mutated; online/offline redistribution feasibility and exam-start state are checked. Execution still requires a separately supplied approved executor.
- Recommendations require human authorization and remain unexecuted (`executed: false`); there is no execution route. Schema **v1.2.0 (D046) is applied**: every GhostTrace attribution is `score_kind = heuristic_score` with `heuristic_score {value, method, calibration_status: uncalibrated}`; no posterior or credible interval is published (report, evidence bundle, GhostBrain hypotheses).

The following are frontend-consumable projections. GhostTrace (`POST /leaks`) and GhostBrain (`/incidents…`, D047) are live HTTP routes; GhostResponse has no production HTTP route (advisory only). The authoritative route list is `docs/API_CONTRACTS.md` and `docs/FRONTEND_INTEGRATION.md`.

GhostTrace `POST /api/v1/exams/{exam}/leaks` response projection:
```json
{
  "adapter_mode": "investigate_forensic_details",
  "submission_evidence_id": "EVD-<opaque-id>",
  "evidence_bundle_id": "EVD-<opaque-id>",
  "evidence_context": {
    "release_evidence_sha256": "<sha256>",
    "audit_snapshot_sha256": "<sha256>",
    "access_basis": "post_release"
  },
  "report": {
    "exam_id": "EX-2026",
    "leak_id": "LK-001",
    "source_class": "inconclusive",
    "limitations": [
      "M1 signed assignment commitment and centre inclusion proofs verified for the authorized inputs; this supports frozen-assignment integrity only, not distribution, release, decryption, or disclosure."
    ]
  },
  "interpretation": "Evidence-based hypotheses with stated uncertainty, not findings of guilt. No operational action is taken automatically."
}
```

GhostBrain `ProductionAnalysisResult.to_dict()` projection (service only; no HTTP route):
```json
{
  "incident_id": "INC-001",
  "exam_id": "EX-2026",
  "status": "analysis_completed",
  "source_evidence_id": "EVD-<opaque-id>",
  "bundle_evidence_id": "EVD-<opaque-id>",
  "ranked_hypotheses": [
    {
      "paper_id": "P-001",
      "ranking_score": 0.71,
      "score_kind": "heuristic",
      "calibration_status": "uncalibrated",
      "individual_guilt_established": false
    }
  ],
  "recommendations": [
    {
      "execution_status": "not_executed",
      "individual_guilt_established": false
    }
  ]
}
```

GhostResponse `RecoveryPlanReport.to_dict()` projection (synthetic/test service only; no production route):
```json
{
  "exam_id": "EX-2026",
  "overall_status": "REVIEW_REQUIRED",
  "exam_started": false,
  "redistribution_available": true,
  "centre_plans": [
    {
      "centre_id": "C001",
      "current_selected_paper_id": "P-001",
      "current_exposure_count": 4,
      "recommended_paper_id": null,
      "status": "REVIEW_REQUIRED",
      "alternatives": [
        {
          "paper_id": "P-002",
          "global_fairness_status": "unavailable",
          "assignment_state_verified": false,
          "viable": false,
          "reason": "Trusted complete assignment-state verification is unavailable or failed."
        }
      ],
      "requires_m1_recommitment": true,
      "notes": ["Trusted complete assignment-state verification is unavailable or failed."]
    }
  ],
  "limitations": ["No alternative paper can be recommended without trusted assignment-state verification."]
}
```
The UI must label generated data as synthetic, avoid probability language for heuristic scores, and render unavailable/pending evidence as uncertainty rather than tampering or confirmation. Opaque evidence IDs are references only; confidential evidence bytes and setter metadata must never be embedded in ordinary HTTP responses.

## Frontend (M4)
- Generate TypeScript types from `backend/schemas/json/*.v1.json` (schema **1.2.0**; render attribution scores by `score_kind`, see docs/SCHEMA_V1_2_MIGRATION.md).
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
