# Decision log

Format: ID · date · decision · rationale · status. Append only; supersede rather than edit.

| ID | Date | Decision | Rationale | Status |
|---|---|---|---|---|
| D001 | 2026-12-10 | Generate 1,500 candidates (3/centre), blind-select 1 per centre, freeze 500 before distribution | Approved architecture; blind selection limits insider targeting | accepted |
| D002 | 2026-12-10 | Python 3.12, FastAPI, Pydantic v2, SQLite (stdlib `sqlite3`), pytest | Team stack; stdlib sqlite avoids ORM overhead for a 24h build | accepted |
| D003 | 2026-12-10 | Contracts live in `backend/schemas` + `backend/core/interfaces.py`, owned by M1 | Teammate directories stay untouched; one place to version | accepted |
| D004 | 2026-12-10 | Separate `QuestionContent` (distributable) from `ProtectedQuestionMetadata` (central-only); setter id is protected | R25; setter id in distributed data would aid targeting | accepted |
| D005 | 2026-12-10 | All contracts `extra=forbid`, frozen, `schema_version="1.0.0"`; timestamps as `...Z` strings | Strict cross-language contracts; secrets can't sneak in as extra fields | accepted |
| D006 | 2026-12-10 | Canonical JSON = sorted keys, no whitespace, UTF-8 (`backend/schemas/canonical.py`) | Byte-stable hashing/signing across modules | accepted |
| D007 | 2026-12-10 | Token layout 16 B header + 3×17 B shares + 32 B time factor = 99 B / 132 B Base64; no inline signature | ≤200 B budget (R14); signature would add 64 B | accepted (layout); crypto pending review |
| D008 | 2026-12-10 | **Conditionally approved, implemented in Phase 2 (D015)**: time factor = X25519 epoch private key for T; package key = HKDF(S_trust ‖ DH(e,centre) ‖ DH(e,time_T)) | Central never learns the time secret; fits 32 B; established primitives only | accepted (implemented) |
| D009 | 2026-12-10 | Added `EncryptedPackage.ephemeral_x25519_public_b64` | Required by D008 to recompute DH secrets at the centre | accepted (pre-freeze, v1.0.0) |
| D010 | 2026-12-10 | Shamir via `pycryptodome` (`Crypto.Protocol.SecretSharing`, 16-byte secrets); other primitives via `cryptography` | `cryptography` has no Shamir; pycryptodome is established and matches 16-byte share size | accepted |
| D011 | 2026-12-10 | ortools, rapidfuzz, scikit-learn, numpy pre-declared in `backend/requirements.txt` | Avoid merge conflicts on the shared requirements file | accepted |
| D012 | 2026-12-10 | Requirements tracked R01–R28; pending tests skip with "PENDING" | Honest reporting: skipped ≠ passed | accepted |
| D013 | 2026-12-10 | Blind selection = superintendent picks opaque A/B/C after the central authority commits a secret random label→paper permutation; no-shows resolved by a fallback seed committed at allocation time. Supersedes the trustee commit-reveal beacon in ARCHITECTURE §5 | Central can't predict the label; superintendent can't see content; no multi-party commit-reveal, so no last-revealer withholding bias | accepted |
| D014 | 2026-12-10 | Contract v1.1.0 (additive): new AuditAction values; AuditEvent gains centre_id, details, signer_key_id, received_at; new AssignmentLeaf, AssignmentProof models | Signed audit + Merkle proofs need them; additive only. Teammates: regenerate types from backend/schemas/json; fixtures updated; "1.0.0" literals must become "1.1.0" | accepted |
| D015 | 2026-12-10 | D008 as implemented: HKDF info = domain ‖ lp(canonical ReleaseContext incl. schema_version, e_pub, centre_pub, time_pub); AAD = domain ‖ canonical ReleaseContext; manifest = Ed25519 over canonical package minus signature, verified only with a pinned authority key | Full context + key binding; package can't nominate its own signer | accepted |
| D016 | 2026-12-10 | Time epoch per exam release context (exam_id, release_at): one X25519 keypair; all centres of an exam share the same 32-byte time factor. Epoch rows immutable (SQLite triggers); registration must be signed by the provisioning authority; release_at must be in the future | Token carries one 32-byte factor; per-exam key is what the official statement requires (time-bound, not per-centre) | accepted |
| D017 | 2026-12-10 | Trustees: in-process objects with separate storage dirs (signing key, sealing key, sealed shares). Shares are sealed (X25519+HKDF+AES-GCM) to the trustee at provisioning; release requires coordinator-signed request + trustee's own APPROVE over the frozen root + Merkle inclusion + commitment match | Central DB never holds trustee keys or plaintext shares; approval is a signature, not a DB counter. Separate processes for trustees are future work | accepted |
| D018 | 2026-12-10 | Token flags: bit0 = offline channel; all other bits must be 0. version must be 1. 4-byte context tag is routing only | Strict header validation | accepted |
| D019 | 2026-12-10 | Added runtime deps httpx, segno (QR), web3 (chain adapter); Hardhat (npm, dev-only) in blockchain/ | Established, free, local-only | accepted |

