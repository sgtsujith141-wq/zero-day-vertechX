# backend/leak_intelligence — Owner: Member 3

**Status: not implemented (Phase 1 placeholder).** Only Member 3 edits this directory.

Implement `ForensicInvestigator` from `backend/core/interfaces.py`:
- Input: `LeakSubmission` (20–90 items), bank `Question`s, `Paper`s, `CentreAssignment`s.
- Output: `LeakReport` with per-item matches, decoy estimate, ≤3 paper attributions, setter
  attributions, posteriors with credible intervals, limitations.
- Must handle ≤10% word edits, ≤20% decoys, partial, fabricated, setter-memory and mixed (≤3 papers) leaks.
- RapidFuzz + scikit-learn are pre-declared in `backend/requirements.txt`.
- Tests go in `tests/leak_intelligence/`. Requirements R19–R24.
- Fixtures: `tests/fixtures/leak_submission.json`, `leak_report.json`.
