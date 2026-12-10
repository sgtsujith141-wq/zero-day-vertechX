# Synthetic Test Credentials & Joint Integration Provisioning Guide

**SECURITY RULE**: Keep mock identities strictly isolated from live integration identities. Never commit real passwords, bearer tokens, Ed25519 private keys, Shamir secret shares, `api_tokens.json`, `operator_token`, or `admit_cards.SYNTHETIC.json` to Git.

---

## 1. Existing Backend Token & Admit-Card Generation (M1 `3711c36`)
When starting M1's FastAPI services in development:
1. **Central API Bearer Tokens** (`backend/api/main.py`): Generated automatically on first startup into `<GHOST_DATA_DIR>/central/api_tokens.json` (mode `0600`) for the 3 central bearer roles:
   - `admin`
   - `operator`
   - `investigator`
2. **Centre & Trustee Keystores / Shares**: Provisioned via M1 CLI (`python -m offline_client keygen --centre-id C001 ...`, trustee storage dirs per `D017`) and passed to `GhostPaperSystem`.
3. **Local Server Operator Token** (`offline_client/server.py`): Generated on startup into `<LOCAL_DATA_DIR>/operator_token` (mode `0600`) and required via `X-Operator-Token` header on `/local/v1/*` operator routes.
4. **Candidate Admit-Card PINs** (`D029`): Generated during package freezing (`<out_dir>/<centre_id>.admit_cards.SYNTHETIC.json`) containing synthetic `scrypt(PIN)` hashes inside the signed bundle roster and temporary test PINs out-of-band.

---

## 2. Joint Integration Synthetic Identity Roster (Provisioning Spec)

| Role Identifier (`RoleId`) | Synthetic Account ID | Exam | Centre | Topics | Permissions / Capabilities | Current Provisioning Mechanism |
|---|---|---|---|---|---|---|
| `exam_authority` | `auth.central.01` | `EX-DEMO2026` | All (Summary) | — | Exam create, generation, allocation, release, early-access grants | **Pending M1 `/api/v1/auth/*`**: currently uses `<ADMIN_BEARER_TOKEN>` from `api_tokens.json` |
| `trustee` (#1–#5) | `trustee.01` .. `trustee.05` | `EX-DEMO2026` | — | — | `trustee:review`, `trustee:approve`, release statement view | Independent Ed25519 keypairs & sealed Shamir shares (`D017`); login wrapper pending M1 auth API |
| `centre_admin` (#1) | `supt.c001` | `EX-DEMO2026` | `C001` | — | Centre-scoped selection, bundle fetch, release, candidate roster, sync | Ed25519 centre key (`offline_client keygen --centre-id C001`) + `<OPERATOR_TOKEN_FROM_FILE>` |
| `centre_admin` (#2, isolation test) | `supt.c002` | `EX-DEMO2026` | `C002` | — | Strictly scoped to `C002`; must receive HTTP `403` on `C001` resources | Ed25519 centre key (`C002`) |
| `paper_setter` (#1) | `setter.s01` | `EX-DEMO2026` | — | `T01..T05` | `question:create_own`, `read_own`, `submit_own` (quota 75) | **Pending M1 `/api/v1/auth/*` & `/setter/*`** |
| `paper_setter` (#2, ownership test) | `setter.s02` | `EX-DEMO2026` | — | `T06..T10` | Own portfolio `S02` only; must receive HTTP `403` on `S01` questions | **Pending M1 `/api/v1/auth/*` & `/setter/*`** |
| `security_ops` | `inv.secops.01` | `EX-DEMO2026` | — | — | `forensics`, `audit`, `operations` (separately authorized server tokens) | Uses `<INVESTIGATOR_BEARER_TOKEN>` from `api_tokens.json`; separate audit/operator tokens |
| `candidate` (#1) | `CAND-SYN-0001` | `EX-DEMO2026` | `C001` | — | `exam:take` on local session server only | Provisioned in `<C001>.bundle.json` (`D029`); PIN distributed via `*.admit_cards.SYNTHETIC.json` |
| `candidate` (#2, isolation test) | `CAND-SYN-0002` | `EX-DEMO2026` | `C002` | — | `exam:take` isolated to `C002`; cannot access `C001` session | Provisioned in `<C002>.bundle.json` (`D029`) |
| `super_admin` (maintenance only) | `maint.admin.01` | — | — | — | Restricted maintenance UI (`/maintenance/admin`) only | Excluded from ordinary portal; manual operator provisioning |

---

## 3. Temporary Credential Delivery & Rotation Rules
1. **Delivery**: Distribute development tokens (`api_tokens.json`, `operator_token`, `*.admit_cards.SYNTHETIC.json`) strictly over local secure channels (0600 file permissions on shared workstation or temporary encrypted channel). Never paste tokens into chat logs, screenshots, PR descriptions, or `frontend/.env`.
2. **Storage in Frontend**: Supply live bearer or `X-Operator-Token` values exclusively via runtime memory state (`LocalOperatorBridge` / in-memory auth session). Sign-out and session expiration clear all in-memory tokens immediately.
3. **Rotation**: Delete temporary integration `<GHOST_DATA_DIR>` and `<LOCAL_DATA_DIR>` directories after each joint session and regenerate `api_tokens.json` + Ed25519 centre keys (`offline_client keygen`) cleanly before the next run.
4. **Mock vs Live Separation**: Mock mode demo credentials (`seedData.ts`, e.g., `m.kulkarni`, `CAND-2026-0042`) only work against `mockServices.ts` when `VITE_DATA_MODE=mock` and MUST NOT be accepted by any live M1 backend service.
