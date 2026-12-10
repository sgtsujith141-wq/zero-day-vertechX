# GhostTrace R19–R24 acceptance (D048)

**Synthetic only.** These are measurements on generated data with known ground truth. They are not real-world accuracy, and they do not calibrate the scores: every published score is an uncalibrated `heuristic_score` (D046).

## Method
- **World (independent of M3's simulator):** M2 GhostForge `build_bank(seed)` with 3,000 templated questions (10 topics, 40 setters), plus `CpSatPaperGenerator` producing 1,500 papers. There are 500 centre assignments with 3 candidates each; the first candidate is selected.
- **Leaks:** built by `tests/leak_intelligence/acceptance.py` from that world.

| Scenario | Requirement | Per repetition |
|---|---|---|
| Clean single-paper leak, 20 / 45 / 90 items | R19 | 3 |
| Partial leak (20–40 items); every item edited ≤ 10% of words (typo, synonym, drop/insert); numbers and code untouched | R20 | 1 |
| Semantic changes: 5 standalone values altered in a 30-item leak | R20 | 1 |
| 20% plausible decoys: value-altered bank stems not present in the bank | R21 | 1 |
| Wholly fabricated: 12 out-of-template items and 13 value-altered stems | R21 | 1 |
| Setter memory: 25 questions by one setter drawn across the bank | R22 | 1 |
| Mixed: 2 and 3 papers, items unique to each paper | R23 | 2 |
| Scattered genuine items with no coherent source (abstention expected) | R24 | 1 |

- **Metric definitions:**
  - An item counts as matched when it is published as `exact`/`edited` with a question id.
  - Decoys published as a match count as false positives.
  - A definitive attribution is wrong when the rank-1 paper (single) or the coalition (mixed) is not a true source.
- **Commands:**
  - `.venv/bin/python scripts/ghosttrace_acceptance.py [--seed S --case-seed C --reps R --out FILE]`
  - Test: `pytest tests/leak_intelligence/test_acceptance_r19_r24.py` (slow; regenerates the world).

## Results (macOS 26.7.3 x86_64, Python 3.12; 2026-12-10)
The GhostTrace fixes (D048) were made while observing the **development** seeds. The **held-out** seeds were run only after the fixes.

| Metric | Development (world 2026, cases 7, 6 reps) | Held-out (world 31337, cases 99, 8 reps) |
|---|---|---|
| Cases / items | 66 / 2,468 | 88 / 3,333 |
| Item matching precision / recall / F1 | 0.9996 / 0.9982 / 0.9989 | 0.9993 / 0.9970 / 0.9981 |
| Top-1 source, single-paper cases | 36/36 | 48/48 |
| Mixed: exact source set / all sources ranked | 12/12 / 12/12 | 16/16 / 16/16 |
| Setter-memory: top setter correct | 6/6 | 8/8 |
| Fabricated: no definitive source (classified FABRICATED) | 6/6 (6/6) | 8/8 (7/8; 1 INCONCLUSIVE) |
| Value-changed items never published as the bank question | 29/29 | 40/40 |
| Scattered no-source leaks: abstained | 5/6 | 8/8 |
| False definitive attributions (all cases) | 1 (a scattered case → `mixed_papers`) | 0 |
| Inconclusive results | 5 | 9 |
| Word-edit fraction (max / mean) | 0.10 / 0.066 | 0.10 / 0.067 |
| Investigation latency, median / p95 / max (s) | 0.161 / 0.218 / 0.232 | 0.154 / 0.220 / 0.242 |
| GhostForge generation (s) | 94.0 | 94.4 |

## Defects found by this harness and fixed (D048)
M3's own simulator passed all of its tests. On the independent GhostForge world, the code as of `8acabde` showed:

1. **Fabricated leaks were attributed to papers (6/6 → `mixed_papers`), and scattered genuine items were forced onto three papers (6/6).**
   - Cause: a fixed cost of 0.85 per unexplained item, against an item evidence weight of about 4.5 on a 1,500-paper world.
   - Fix: the unexplained cost is now `unexplained_penalty_scale × mean evidence weight of the matched items`. It is scale-aware and does not affect hypotheses that explain every item.
2. **Value-altered items counted as evidence for the original question's paper.**
   - Fix: matches carrying a contradicting change are excluded from attribution and listed as conflicting evidence. The contradicting changes are a value present in the leak but not in the bank, a negation change or an operator change.
   - In the public `LeakReport` they are published as `decoy` with no question id. The nearest question and the changes stay in the vaulted bundle.
3. **Number tokenizer.**
   - Digits inside identifiers were extracted (`alt_63` → `3`, `x12` → `2`).
   - Units matched the prefix of the next word (`-4 and` → `-4 a`).
   - A value missing or garbled in transcription is now `numeric_value_missing`, which is informational and not contradicting.
4. **Competing explanations** now always include the best hypothesis of each evaluated family, with its uncalibrated score.
5. **Setter-memory reports** now state that authorship is not proof of disclosure.
6. **Report ids** were `LR-{leak_id}` truncated to 64 characters, so distinct long leak ids could collide. Ids that would exceed 64 characters are now hashed.

## Limitations
- The world is synthetic and templated. Real leaks (OCR noise, paraphrase, translation, partial screenshots) are not measured here.
- Ambiguous overlapping sources were not generated as a dedicated scenario. In the development world the largest overlap between any two of the 1,500 papers is 14 questions (mean 2.64), so a leak of 20 or more items drawn only from two papers' shared questions cannot be built from it. Abstention is measured with scattered items instead.
- Scores are heuristic rankings. ECE/Brier from `benchmark.py` are synthetic diagnostics and do not calibrate anything.
- No attribution identifies or accuses an individual.
