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
| D008 | 2026-12-10 | **Proposed**: time factor = X25519 epoch private key for T; package key = HKDF(S_trust ‖ DH(e,centre) ‖ DH(e,time_T)) | Central never learns the time secret; fits 32 B; established primitives only | **proposed — needs review before Phase 2** |
| D009 | 2026-12-10 | Added `EncryptedPackage.ephemeral_x25519_public_b64` | Required by D008 to recompute DH secrets at the centre | accepted (pre-freeze, v1.0.0) |
| D010 | 2026-12-10 | Shamir via `pycryptodome` (`Crypto.Protocol.SecretSharing`, 16-byte secrets); other primitives via `cryptography` | `cryptography` has no Shamir; pycryptodome is established and matches 16-byte share size | accepted |
| D011 | 2026-12-10 | ortools, rapidfuzz, scikit-learn, numpy pre-declared in `backend/requirements.txt` | Avoid merge conflicts on the shared requirements file | accepted |
| D012 | 2026-12-10 | Requirements tracked R01–R28; pending tests skip with "PENDING" | Honest reporting: skipped ≠ passed | accepted |
