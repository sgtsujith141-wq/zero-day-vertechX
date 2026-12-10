# Threat model and security assumptions

> Applies to the **proposed** design in `docs/ARCHITECTURE.md` §4–§6. None of it is implemented
> yet; these are the assumptions the implementation must state and test against.

## 1. Assets
Paper contents before T · answer keys and difficulties · setter identities · which candidate
was selected for which centre · trustee shares · centre credentials · time-epoch private keys ·
audit and assignment records.

## 2. Actors and trust
| Actor | Trust | May learn before T |
|---|---|---|
| Central authority (provisioning) | **Trusted during provisioning only**; must erase ephemeral keys `e` and `S_trust` after splitting/encrypting | everything it generated |
| Trustees (5) | Individually untrusted; any 2 may be malicious | own shares, ciphertext commitments |
| Centre authorities (500) | Untrusted for confidentiality before T | own package ciphertext, own credential |
| Time service | **Trusted not to reveal `time_priv_T` before T and to keep a correct clock**; isolated from trustees, centres and central after setup | nothing about papers |
| Network / SMS channel | Fully adversarial (read, replay, drop, modify) | tokens after T only |
| Investigators | Trusted for leak analysis | central-only data |

## 3. Security claims (to be tested)
- **C1 Threshold (R11):** fewer than 3 trustee shares give no information about `S_trust` (Shamir).
- **C2 Centre binding (R12):** without the centre's X25519 private key, `Z_centre` is unknown.
- **C3 Time lock (R13, R27):** before T, *all trustees and all centres colluding* hold `S_trust` and
  every `Z_centre` but not `Z_time`, which requires `time_priv_T` held only by the time service.
  No local clock is trusted.
- **C4 Binding (R16):** a token for exam/centre/paper X fails against any other package (HKDF info,
  GCM AAD, context tag and per-context share commitments differ).
- **C5 Integrity (R17, R18):** assignments cannot change after freeze without breaking the signed
  Merkle root / chain anchor; the audit chain is tamper-evident.
- **C6 Disclosure control (R10, R25):** unselected candidates and protected metadata never leave the
  central authority; distributed plaintext contains no answers.

## 4. Explicit limitations (must stay in final report)
1. **Time service is a single trust point.** If it colludes or is compromised, C3 reduces to
   C1+C2. Mitigation options (not planned for hackathon): threshold time service (e.g. drand/tlock).
2. **Provisioning trust.** If central retains `e` or `S_trust`, it can decrypt early. Mitigated only
   procedurally (trusted provisioning, audit events), not cryptographically.
3. **Post-T leaks** by centres are out of scope for prevention; they are handled by leak attribution.
4. **Token has no inline signature** (size); authenticity relies on signed preloaded commitments.
   A forged token is rejected but can cause denial of service at that centre.
5. **Simulated** SMS/QR, local blockchain and co-located time service in the demo: independence is
   modelled, not physically enforced.
6. 16-byte Shamir secret (128-bit) is combined with two 256-bit DH secrets in HKDF; the time-lock
   strength rests on X25519, not on the 128-bit share secret.
7. Fixture keys/signatures are fake and must never be used as real material.

## 5. Out of scope
Physical exam-hall cheating, candidate impersonation, side channels on local servers, DoS on
central infrastructure.
