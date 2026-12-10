# Research notes

Background for design choices. Verify specifics against primary sources before quoting them in
the final presentation.

## Fairness — Rasch model
- P(correct | θ, b) = 1 / (1 + e^−(θ−b)). Expected paper score at θ = Σ_i P(θ, b_i) over 90 items
  (1 mark each). Requirement: max − min across papers ≤ 0.5 at θ ∈ {−1, 0, +1}.
- Matching expected scores at three θ points constrains the difficulty distribution, not just the
  mean; balancing per-topic difficulty sums is a useful CP-SAT heuristic (M2 to evaluate).

## Paper construction
- OR-Tools CP-SAT handles exact cardinality (9/topic, ≤6/setter) as linear constraints; expected
  score at each θ is linear in item-selection variables once P(θ, b_i) is precomputed (scale to
  integers for CP-SAT).
- Overlap control: limit per-question reuse across 1,500 papers (3,000 Qs × reuse r ≥ 135,000
  slots ⇒ average reuse ≈ 45). Pairwise overlap therefore cannot be near zero; report it honestly.

## Threshold and time-release cryptography
- Shamir secret sharing (1979): t-of-n, information-theoretic for < t shares.
- Time-lock options considered:
  1. Trusted time service revealing a per-epoch X25519 private key (chosen, D008) — simple,
     32-byte factor, standard primitives; single trust point.
  2. drand + tlock (threshold BLS, identity-based encryption to a future round) — removes the
     single time-service trust point; heavier dependency and pairing crypto; reveal is a BLS
     signature (larger than 32 B). Candidate future work.
  3. Rivest–Shamir–Wagner time-lock puzzles — sequential work, poor precision; rejected.
- HKDF (RFC 5869), X25519 (RFC 7748), Ed25519 (RFC 8032), AES-GCM (NIST SP 800-38D).

## Leak attribution
- Fuzzy matching with RapidFuzz (token-set / Levenshtein ratios) tolerates ≤10% word edits.
- Decoy detection: items with low best-match similarity against the bank.
- Attribution: each matched question narrows the set of candidate papers containing it;
  likelihood-based posteriors over papers (and mixtures of ≤3) with bootstrap or Bayesian
  credible intervals. Setter-memory leaks show single-setter concentration across papers rather
  than consistency with one paper.

## Architecture inspiration
- JEE-style computer-based testing: central authority → local exam servers → candidate terminals,
  with papers preloaded encrypted and keys released close to start time.
