# Architecture

> Sections marked **(proposed)** are designs for Phase 2+ and are **not implemented**.
> They are to be reviewed before cryptographic implementation begins.

## 1. Tiers (JEE-inspired)

```
 Central Authority (FastAPI + SQLite)          Independent Time Service
 ├─ question bank (central-only metadata)      └─ per-T X25519 epoch keypair:
 ├─ paper engine (M2) / fairness                  public key published early,
 ├─ selection + freeze + Merkle (M1)              private key revealed only at T
 ├─ encryption + package signing (M1)
 ├─ trustee approval + release (M1)            Five Trustees (Ed25519 keys + shares)
 ├─ leak intelligence (M3)
 └─ dashboard API ──► Frontend (M4)            Local blockchain (Solidity) — anchors

 Local Examination Server (per centre, 500)
 ├─ preloaded EncryptedPackage + centre X25519 credential
 ├─ online: fetch ReleaseToken / offline: enter 132-char token (SMS/QR)
 └─ serves decrypted DistributedPaper to Candidate Terminals on the LAN
```

## 2. Module boundaries
All cross-module data uses `backend/schemas/models.py`; behaviour contracts are the Protocols in
`backend/core/interfaces.py`. Modules never import each other's internals; the API layer (M1)
composes them.

## 3. Data classification
| Class | Examples | Where it may go |
|---|---|---|
| CENTRAL-ONLY | `ProtectedQuestionMetadata`, `Paper`, candidate ids in `CentreAssignment`, unselected papers, `LeakReport` | central DB only |
| DISTRIBUTABLE | `DistributedPaper` | only as ciphertext inside `EncryptedPackage` before T |
| PUBLIC | `Centre` public keys, commitments, signatures, `AssignmentCommitment`, `AuditEvent`, `TrusteeApproval` | anywhere |

## 4. Release key schedule (implemented — D008/D015, `backend/security/package.py`)

Per package (one exam, one centre, its selected paper):

| Factor | Size | Holder before T | Purpose |
|---|---|---|---|
| `S_trust` | 16 B | Shamir 3-of-5 shares, one per trustee (sealed in each trustee's own store) | threshold approval (R11) |
| `Z_centre = X25519(e, centre_pub)` | 32 B | centre (X25519 private credential generated at the centre) | centre binding (R12) |
| `Z_time = X25519(e, time_pub_T)` | 32 B | nobody: needs `time_priv_T`, held only by the separate time-service process | time lock (R13, R27) |

```
e          = fresh ephemeral X25519 key (private part discarded after encryption)
ctx        = canonical_json(ReleaseContext)   # schema_version, exam, centre, paper, T, package_id,
                                               # e_pub, centre_pub, time_pub_T
K          = HKDF-SHA256(ikm = S_trust || Z_centre || Z_time, salt = random 32 B,
                         info = domain("package-key") || lp(ctx))            -> 32 B
ciphertext = AES-256-GCM(K, random 96-bit nonce, canonical DistributedPaper, AAD = domain("package-aad") || ctx)
manifest   = { ctx, salt, nonce, ciphertext, commit(share_i, ctx) i=1..5, commit(time_pub_T),
               centre credential commitment }  -- Ed25519-signed by the central authority
```

Decryption requires **all three** factors. The centre verifies the manifest only with a pinned
authority key. The time service registers one X25519 epoch per (exam, T) on an authority-signed
request, stores the private key in clamped (canonical) form (D025) and reveals it only when its own
clock reaches T. No centre-side clock is ever consulted (R27).

### Compact offline token (implemented, measured 99 B raw / 132 B Base64)
```
header 16 B : version u8 | flags u8 | exam_short u16 | centre_index u16 | paper_index u16 |
              release_epoch u32 | context_tag 4 B (truncated SHA-256 of ctx)
shares 51 B : 3 × (trustee_id u8 | Shamir share 16 B)
time   32 B : time_priv_T (canonical clamped encoding; non-canonical rejected)
total  99 B raw  → 132 B Base64   (limit 200 B; one 160-char SMS)
```
Flag bit 0 = offline channel; each import path requires its own flag value (D026).
The token carries no signature (an Ed25519 signature would add 64 B). Instead every component is
checked against the **signed, preloaded** commitments in the package: shares against
`H(share_i || ctx)`, `time_priv_T` by recomputing `time_pub_T` and comparing to
`H(time_pub_T)`. Context fields are bound via `context_tag`, HKDF `info` and GCM AAD; a token for
another centre/paper fails authentication. Codec: `backend/schemas/token_codec.py`.

## 5. Lifecycle, selection and freeze (implemented)
`DRAFT → GENERATED → SELECTED → FROZEN → DISTRIBUTED → RELEASE_READY → RELEASED → CLOSED`
(`backend/core/lifecycle.py`, persisted in `exams` + `exam_transitions`). Each artefact depends only
on earlier ones (D020): papers → allocation → selection → packages + Merkle root → approvals bind the
root → release.

1. 1,500 candidate papers pass the M1 gate (D023). Today they come from the labelled SYNTHETIC
   fixture adapter (D024), not from GhostForge.
2. Allocation: 3 distinct candidates per centre. Global uniqueness is enforced by the database
   (`allocation_papers` primary key, D021).
3. Blind selection (D013): each centre gets a secret random label→paper mapping (A/B/C), committed
   with a salt. The superintendent signs a label with the centre's Ed25519 key and never sees which
   paper it maps to. Centres that do not choose fall back to `HMAC-SHA256(seed, exam|centre) mod 3`.
   The seed's commitment is published in the allocation commitment *before* selection and revealed
   at finalize. This replaces the earlier trustee-beacon draft: randomness comes from central's secret
   mapping plus the precommitted seed, and selection is auditable after finalize.
4. Freeze: only the selected paper is encrypted per centre (500 packages). Trustee deposits are made
   before the package row is written (D022). Leaf = `SHA-256(0x00 || domain || canonical
   AssignmentLeaf)`, interior node = `SHA-256(0x01 || L || R)`. The root is Ed25519-signed and stored
   in the append-only `assignment_roots`; the original root is never replaced. Per-centre inclusion
   proofs are available.
5. Distribution writes a verified bundle per centre: signed package, proof, signed root and a signed
   scrypt-PIN roster for synthetic admit cards (D029).

## 6. Release
- **Online:** centre-signed, nonce-fresh request (D027) → gates (state, quorum ≥3 valid trustee
  approvals over the root, Merkle inclusion against the *original* root, time-service reveal) →
  each trustee independently checks policy and returns its share → 99-byte token. Idempotent per
  centre.
- **Offline:** operator issues the same token with the offline flag. It travels by QR, simulated SMS
  or manual entry. `offline_client` verifies the bundle and token against pinned keys and decrypts
  with no network: no backend, chain or time service (shown in a socket-blocked subprocess).
- **Local exam server** (`offline_client/server.py`): the paper stays in memory only, responses
  carry `Cache-Control: no-store`, candidate sessions use PINs, shuffling is per candidate (options
  are not shuffled when they are order-dependent), sessions survive a restart, and the local signed
  audit chain syncs every 10 minutes when online.

## 7. Integrity and audit (implemented)
- **Audit:** each actor (central authority, each centre) keeps an Ed25519-signed hash chain. The
  central store is append-only (triggers). Ingest is idempotent, rejects gaps and forgeries, and
  records forks in `audit_conflicts`. Checkpoints (local, plus on-chain when configured) detect
  truncation and rewrites by a compromised signer, which hash chaining alone cannot.
- **GhostChain:** `blockchain/contracts/GhostLedger.sol` stores write-once roots and checkpoints
  per exam/chain key, writable only by authorized anchor addresses. `backend/integrity/chain.py`
  (web3) deploys it and calls it. Release never depends on the chain.

## 8. Process topology (as tested)
| Process | Port | Notes |
|---|---|---|
| backend (FastAPI, `backend.api.main:app`) | 8000 | SQLite at `data/central.sqlite3`; keys in `data/central`, `data/trustees/T1..T5` |
| time_service (`python -m time_service`) | 8100 | own data dir and key; pinned by the backend (TOFU pin file) |
| Hardhat node (`cd blockchain && npx hardhat node`) | 8545 | optional; local, single operator |
| local exam server (`python -m offline_client serve`) | per centre | no dependency on central for decryption |

The five trustees run in-process with separate key/share directories. They are not separate
machines or processes.
