# backend/paper_engine — Owner: Member 2

**Status: not implemented (Phase 1 placeholder).** Only Member 2 edits this directory.

Implement, in this package:
- `PaperGenerator` and `FairnessVerifier` from `backend/core/interfaces.py`.
- Input: 3,000 `Question` records (`backend/schemas/models.py`). Output: 1,500 `Paper` + one `FairnessReport`.
- Constraints: 90 unique Qs, exactly 9 per topic, ≤6 per setter, distinct papers, Rasch
  spread ≤0.5 at θ ∈ {−1, 0, +1}, controlled overlap/question reuse. OR-Tools CP-SAT suggested.
- `render()` must produce a `DistributedPaper` with **no** answer key, difficulty or setter id.
- Tests go in `tests/paper_engine/`. Requirements R03–R09 (docs/TESTING.md).
- Fixtures: `tests/fixtures/question.json`, `paper.json`, `distributed_paper.json`, `fairness_report.json`.
