# GhostForge (M2) — Integration Contract

Source of truth: `backend/schemas/models.py` (v1.0.0, owner M1), `backend/core/interfaces.py`,
`backend/schemas/canonical.py`, `docs/INTEGRATION.md`. GhostForge creates **no** duplicate schemas.

## Interfaces M2 implements (backend/core/interfaces.py)
| Protocol | Method | M2 class (per docs/INTEGRATION.md) | Factory in `backend/paper_engine/__init__.py` |
|---|---|---|---|
| `PaperGenerator` | `generate(bank, num_papers, seed) -> list[Paper]`; `render(paper, bank) -> DistributedPaper` | `generator.CpSatPaperGenerator` | `make_paper_generator()` |
| `FairnessVerifier` | `verify(papers, bank, report_id) -> FairnessReport` | `fairness.RaschFairnessVerifier` | `make_fairness_verifier()` |

Conformance test: `isinstance(make_paper_generator(), PaperGenerator)`.

## Shared models used (actual fields)
- `Question` = `content: QuestionContent` + `protected: ProtectedQuestionMetadata`; ids must match.
  - `QuestionContent`: `question_id` (`Q\d{4}`), `topic_id` (`T01`–`T10`), `stem` (1–4000), `options` (exactly A,B,C,D; text 1–1000).
  - `ProtectedQuestionMetadata`: `question_id`, `setter_id` (`S01`–`S40`), `correct_option`, `difficulty` float **[-4, 4]**, `content_sha256` = `canonical_sha256(QuestionContent)`.
- `Paper` (CENTRAL-ONLY): `paper_id` (`P\d{4}`), `exam_id` (`EX-…`), `status` (default `candidate`), `question_ids` (90, unique, **ordered**), `topic_counts` (all 10 topics = 9), `setter_counts` (only setters with ≥1; each 1..6; sum 90), `generator_version` (≤64), `generation_seed` (≥0), `paper_sha256`.
- `DistributedPaper`: `paper_id`, `exam_id`, `questions: list[QuestionContent]` (90), `marks_per_question=1`. No answer/difficulty/setter by construction.
- `FairnessReport`: `report_id` (≤64), `exam_id`, `generated_at` (UTC `…Z`), `paper_ids`, `ability_levels` (default -1,0,1), `max_allowed_spread` (0.5), `spreads: list[AbilitySpread{ability,min,max,spread}]` (spread must equal max−min ±1e-6), `expected_scores` (optional), `max_setter_questions_in_any_paper`, `max_question_reuse`, `max_pairwise_overlap`, `mean_pairwise_overlap`, `all_constraints_satisfied`, `passed`, `notes`.
- `CentreAssignment` (M1-owned): `centre_id` (`C\d{3}`), `candidate_paper_ids` (exactly 3 distinct), `selected_paper_id` ∈ candidates, `frozen`, `frozen_at`, `merkle_leaf_sha256`, `selection_commitment`.
- `AuditEvent` (M1-owned): actions include `question_bank_loaded`, `papers_generated`, `fairness_verified`. M2 does not write audit events; M1 logs them when wiring.

All models: `extra="forbid"`, frozen, `schema_version="1.0.0"`. Constants come from `backend/schemas/common.py` — M2 imports them, never redefines.

## Per-member deliverables
**M1 (security/selection):** `list[Paper]` (1,500, status=candidate), `FairnessReport`, proposed centre→3-candidate grouping (see open issue O2), `render()` → `DistributedPaper` (answer-free), paper fingerprints. M2 provides `validate_selection(assignments, papers, bank) -> FairnessReport` over M1's 500 selected papers; M2 **never** sets `status=selected` or freezes assignments.

**M3 (forensics):** bank (`Question` list), papers with ordered `question_ids`, `paper_sha256`, question→paper membership index, setter portfolios, question/setter exposure. Delivered as a CENTRAL-ONLY JSON export (no shared schema exists — see O3).

**M4 (dashboard):** `FairnessReport` + aggregate generation stats (counts, spreads, topic distribution, exposure histograms, overlap, timings) without question text or answers. Delivered via M1's `DashboardService.summary()` (dict) — M2 supplies the dict content.

## Open issues needing team decision
- **O1 — `paper_sha256` encoding mismatch.** Schema says "SHA-256 of canonical ordered question_ids"; fixture (`backend/schemas/examples.py:115`) uses `sha256(",".join(qids))`. Proposal: adopt `canonical_sha256(question_ids)` (JSON list) via `backend/schemas/canonical.py` and M1 regenerates the fixture — or M1 confirms comma-join. **Blocks fingerprint compatibility with M1/M3.**
- **O2 — Who allocates 3 candidates per centre?** `CentreSelector.commit_and_select(... papers ...)` docstring says M1 "allocate[s] 3 candidates per centre". Prompt requirement says M2 minimises overlap within each centre's triple. Proposal: M2 outputs papers in triples (P0001–P0003 → group 1, …) optimised for low intra-triple overlap, plus a non-binding `centre_groups` export; M1 decides final centre mapping. `Paper` has no `centre_id`, so no schema change needed.
- **O3 — No shared schema for forensic index / exposure / performance metrics.** M2 will emit plain JSON under a M2-owned format (documented here) unless M1 wants new models.
- **O4 — Combination fingerprint.** Distinctness must hold on the *set*, not order. M2 will compute `sha256` of sorted ids internally (validator + forensic export); not added to `Paper` (extra=forbid).
- **O5 — Topic names.** Schemas define only `T01`–`T10`. M2 maps them to 10 CS topics internally (question text only); no schema impact.
