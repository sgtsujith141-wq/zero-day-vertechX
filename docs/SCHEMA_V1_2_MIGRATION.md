# Shared schema v1.2.0 — uncertainty contract (D046)

Approved by M3 (2026-12-10). Branch `m1/schema-v1.2.0`. **Breaking.** Every contract object now carries `schema_version: "1.2.0"`, and v1.1.0 payloads are rejected (strict, `extra="forbid"`).

## What changed
| Model | v1.1.0 | v1.2.0 |
|---|---|---|
| `PaperAttribution` | `posterior: float`, `credible_interval: [lo, hi]` | `score_kind` + exactly one of `heuristic_score` / `calibrated_posterior` |
| `SetterAttribution` | `posterior: float` | same as `PaperAttribution` |
| `LeakReport` | — | `score_kind` (required); must equal the `score_kind` of every attribution |
| new `ScoreKind` | | `"heuristic_score"` \| `"calibrated_posterior"` |
| new `HeuristicScore` | | `{value ∈ [0,1], method (1–128 chars), calibration_status: "uncalibrated"}`. **No probability, no interval** |
| new `CalibratedPosterior` | | `{probability ∈ [0,1], credible_interval [lo, hi] with 0 ≤ lo ≤ probability ≤ hi ≤ 1, credible_level ∈ (0,1), calibration_reference}` |

Validation rules:
- `score_kind=heuristic_score` requires `heuristic_score` and forbids `calibrated_posterior`, and vice versa.
- A missing `score_kind`, both representations at once, an unknown kind, or the old `posterior` / `credible_interval` fields → 422 / ValidationError.
- `calibrated_posterior` may be used **only** when calibration was measured on held-out data. `calibration_reference` must point to that evaluation (ECE/Brier report id). Synthetic benchmark calibration alone does not qualify, so today's GhostTrace output is `heuristic_score`.

Tests: `tests/test_uncertainty_contract.py`. Schemas: `backend/schemas/json/*.v1.json`; fixture `tests/fixtures/leak_report.json`.

## M3 (GhostTrace / GhostBrain) — required before merging
With v1.2.0, 29 of 80 `tests/leak_intelligence` tests fail. All fail with the same cause: v1.1.0 attribution fields → `extra_forbidden`. Measured on this branch, without M3's code changed.
1. `backend/leak_intelligence/attribution.py` (~L350–371):
   ```python
   PaperAttribution(..., score_kind=ScoreKind.HEURISTIC_SCORE,
                    heuristic_score=HeuristicScore(value=p_post, method="GhostTrace tempered-softmax ranking"))
   SetterAttribution(..., score_kind=ScoreKind.HEURISTIC_SCORE,
                     heuristic_score=HeuristicScore(value=s_post, method="GhostTrace setter ranking"))
   ```
   Drop `posterior_credible_interval(...)` from the report path; internal use is fine. `build_leak_report(...)` must pass `score_kind=ScoreKind.HEURISTIC_SCORE` to `LeakReport`.
2. Readers: `benchmark.py:114` (`top_pa.posterior`) and `brain/production.py:771,781` (`attribution.posterior`) → `a.heuristic_score.value` (or `a.calibrated_posterior.probability` when `score_kind` is calibrated).
3. `ForensicEvidenceBundle` / limitation text: stop calling heuristic values "posteriors" in reports.
4. Tests asserting `posterior` / `credible_interval` → assert `score_kind == "heuristic_score"` and that no interval is present.
5. Also still open from before: the two `adapter_mode == "investigate_with_evidence"` assertions → `"investigate_forensic_details"`.

## M4 (frontend) — required
- Regenerate TS types from `backend/schemas/json/`. Every object's `schema_version` is now `"1.2.0"`.
- Render by `score_kind`:
  - `heuristic_score`: "ranking score (uncalibrated)". **No %, "probability", "likelihood", "confidence of guilt" or interval bar.**
  - `calibrated_posterior`: probability + interval + `credible_level`, labelled with `calibration_reference`.
- Never infer individual guilt from either kind.

## M2 / data
- Stored GhostForge exports (`data/ghostforge/*/restricted/ingest_request.json`) carry `schema_version: "1.1.0"` and are rejected by `papers:ingest`. Regenerate them with the CLI, or use `POST papers:generate`, which builds v1.2.0 objects in-process. No M2 code change is needed: M2 models use the default version.
