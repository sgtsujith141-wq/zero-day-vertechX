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

## 4. Release key schedule (proposed — Phase 2, pending review)

Per package (one exam, one centre, its selected paper):

| Factor | Size | Holder before T | Purpose |
|---|---|---|---|
| `S_trust` | 16 B | Shamir 3-of-5 shares, one per trustee | threshold approval (R11) |
| `Z_centre = X25519(e, centre_pub)` | 32 B | centre (via its X25519 private credential) | centre binding (R12) |
| `Z_time = X25519(e, time_pub_T)` | 32 B | nobody: needs `time_priv_T`, held only by time service | time lock (R13, R27) |

```
e          = fresh ephemeral X25519 key (private part erased after encryption)
ctx        = canonical_json(ReleaseContext)            # exam, centre, paper, T, package_id
K          = HKDF-SHA256(ikm = S_trust || Z_centre || Z_time, salt = random 32 B,
                         info = "ghost-paper/v1/package-key" || ctx)        -> 32 B
ciphertext = AES-256-GCM(K, nonce 96-bit random, plaintext = canonical DistributedPaper, AAD = ctx)
package    = { ctx, e_pub, salt, nonce, ciphertext, H(share_i || ctx) for i=1..5,
               H(time_pub_T), Ed25519 signature by central authority }
```

Decryption at the centre requires **all three**: ≥3 trustee shares (→ `S_trust`), the centre's
X25519 private key, and `time_priv_T` (revealed by the time service at T). The local clock is
never trusted (R27).

### Compact offline token (design target — byte layout implemented, crypto not)
```
header 16 B : version u8 | flags u8 | exam_short u16 | centre_index u16 | paper_index u16 |
              release_epoch u32 | context_tag 4 B (truncated SHA-256 of ctx)
shares 51 B : 3 × (trustee_id u8 | Shamir share 16 B)
time   32 B : time_priv_T
total  99 B raw  → 132 B Base64   (limit 200 B)
```
The token carries no signature (an Ed25519 signature would add 64 B). Instead every component is
checked against the **signed, preloaded** commitments in the package: shares against
`H(share_i || ctx)`, `time_priv_T` by recomputing `time_pub_T` and comparing to
`H(time_pub_T)`. Context fields are bound via `context_tag`, HKDF `info` and GCM AAD; a token for
another centre/paper fails authentication. Codec: `backend/schemas/token_codec.py`.

## 5. Selection and freeze (proposed — Phase 2/3)
1. M2 produces 1,500 candidates; M1 allocates 3 per centre (each candidate used by exactly one centre).
2. Publish commitment `H(exam || allocation || beacon_commitment)`.
3. Beacon = commit-reveal randomness from the 5 trustees (unknown at generation time). Selection
   index per centre = `HMAC-SHA256(beacon, centre_id) mod 3`.
4. Freeze 500 `CentreAssignment`s. Leaf = `H(exam || centre || selected paper_sha256 || ciphertext_sha256)`
   (candidate ids are **not** in the public leaf). Merkle root signed and anchored.
5. Only the selected paper is ever encrypted for a centre; unselected candidates never leave the
   central authority.

## 6. Integrity and audit (proposed)
- `AuditEvent` hash chain: `event_sha256 = H(prev_event_sha256 || canonical body)`; periodic
  checkpoints anchored on the local chain.
- Merkle inclusion proofs per centre via `AssignmentIntegrityService.prove`.

## 7. Implemented now (Phase 1)
FastAPI app with `/health` and schema discovery, SQLite migrations (`schema_meta`,
`audit_events`), shared contracts, JSON Schemas, synthetic fixtures, token byte-layout codec,
tests. Nothing in §4–§6 is implemented.
