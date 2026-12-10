# Project specification

## Goal
Demonstrate, end-to-end and with measured evidence, an examination pipeline that is **fair**
(equivalent papers), **confidential until T** (threshold + time-locked release, online and
offline), **accountable** (verifiable assignments and audit), and **forensically traceable**
(leak attribution with uncertainty).

## End-to-end flow
1. **Bank** — load 3,000 synthetic questions (40 setters × 75, 10 topics). Split into
   `QuestionContent` (distributable) and `ProtectedQuestionMetadata` (central-only).
2. **Generate** (M2) — 1,500 candidate `Paper`s satisfying R05–R09.
3. **Verify fairness** (M2) — independent `FairnessReport`; pipeline halts unless `passed`.
4. **Allocate & select** (M1) — 3 candidates per centre; commit; blindly select 1 using
   randomness unavailable when papers were generated; freeze 500 `CentreAssignment`s.
5. **Commit** (M1) — Merkle root over frozen assignments, Ed25519-signed, anchored on a local chain.
6. **Encrypt** (M1) — one `EncryptedPackage` per centre (selected paper only), key bound to
   trustee secret, centre credential and time-epoch key; distribute before T.
7. **Approve** (M1) — five trustees sign approvals; ≥3 required.
8. **Release at T** (M1) — time service reveals the epoch key. Online centres fetch a
   `ReleaseToken`; 100 offline centres receive the 132-char Base64 token by (simulated) SMS/QR.
9. **Decrypt** (M1) — local server verifies token components against signed commitments, decrypts.
10. **Investigate** (M3) — `LeakSubmission` → `LeakReport`.
11. **Report** (M1+M4) — dashboard and `ComplianceResult` against R01–R28.

## Non-goals (hackathon scope)
- Real SMS gateway, HSMs, production PKI, real candidate data, multi-machine deployment.
- Candidate terminal UI beyond a demo view.

## Definition of done
Every requirement in `docs/TESTING.md` has a passing automated test, the compliance endpoint
reports measured values, and `docs/THREAT_MODEL.md` states the residual risks.
