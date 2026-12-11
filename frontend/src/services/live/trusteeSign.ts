/**
 * Trustee signing INSIDE the trustee's browser (D062). Byte-compatible with trustee_signer/core.py:
 *   keystore  ghost-paper/trustee-keystore/v1: scrypt(N=2^15,r=8,p=1, 32 B) -> AES-256-GCM, AAD "FORMAT|id|public_b64"
 *   statement {domain, exam_id, merkle_root_sha256, release_at, num_assignments, trustee_id, decision}
 *   sha       SHA-256("ghost-paper/v1/trustee-approval\0" || canonical_json(statement))   (hex)
 *   signature Ed25519(priv, "ghost-paper/v1/trustee-approval\0" || bytes.fromhex(sha))
 *   commitment check: Ed25519 by the PINNED authority key over "ghost-paper/v1/assignment-root\0" ||
 *             canonical_json(commitment without signature_b64 / chain_tx_hash)
 * The passphrase, the decrypted key and the keystore never leave this module; nothing is stored anywhere.
 * Libraries: @noble/hashes, @noble/curves, @noble/ciphers (audited, zero-dependency, bundled: no CDN).
 */
import { gcm } from '@noble/ciphers/aes.js'
import { ed25519 } from '@noble/curves/ed25519.js'
import { scryptAsync } from '@noble/hashes/scrypt.js'
import { sha256 } from '@noble/hashes/sha2.js'

export const KEYSTORE_FORMAT = 'ghost-paper/trustee-keystore/v1'
const enc = new TextEncoder()

export class SignerError extends Error {}

export function b64d(s: string, expectedLen?: number): Uint8Array {
  let bin: string
  try {
    bin = atob(s)
  } catch {
    throw new SignerError('invalid Base64')
  }
  const out = Uint8Array.from(bin, (c) => c.charCodeAt(0))
  if (expectedLen !== undefined && out.length !== expectedLen) throw new SignerError(`expected ${expectedLen} bytes, got ${out.length}`)
  return out
}
export function b64e(b: Uint8Array): string {
  let s = ''
  for (const x of b) s += String.fromCharCode(x)
  return btoa(s)
}
const hex = (b: Uint8Array) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')
const fromHex = (h: string) => Uint8Array.from(h.match(/../g) ?? [], (x) => parseInt(x, 16))
const concat = (...parts: Uint8Array[]) => {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0))
  let o = 0
  for (const p of parts) { out.set(p, o); o += p.length }
  return out
}
const domain = (label: string) => enc.encode(`ghost-paper/v1/${label}\0`)

/** Python json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) for JSON-safe values. */
export function canonicalJson(v: unknown): string {
  if (v === null || typeof v !== 'object') {
    if (typeof v === 'number' && !Number.isInteger(v)) throw new SignerError('non-integer numbers are not canonicalised here')
    return JSON.stringify(v)
  }
  if (Array.isArray(v)) return `[${v.map(canonicalJson).join(',')}]`
  const o = v as Record<string, unknown>
  return `{${Object.keys(o).sort().map((k) => `${JSON.stringify(k)}:${canonicalJson(o[k])}`).join(',')}}`
}

/** backend.security.primitives.key_id */
export function keyId(pub: Uint8Array): string {
  return hex(sha256(concat(enc.encode('ghost-paper/v1/key-id\0'), pub))).slice(0, 16)
}

export interface Keystore {
  trustee_id: number
  public_b64: string
  key_id: string
  authority_public_b64: string | null
  kdf: { n: number; r: number; p: number; salt_b64: string }
  nonce_b64: string
  ciphertext_b64: string
}

/** Parse and structurally validate a keystore file (no secret involved yet). */
export function parseKeystore(text: string): Keystore {
  let d: Record<string, unknown>
  try {
    d = JSON.parse(text) as Record<string, unknown>
  } catch {
    throw new SignerError('not a JSON file')
  }
  if (d.format !== KEYSTORE_FORMAT) throw new SignerError('not a GhostPaper trustee keystore')
  const kdf = d.kdf as Keystore['kdf'] & { name?: string }
  if (!kdf || kdf.name !== 'scrypt' || !kdf.salt_b64) throw new SignerError('keystore KDF is not scrypt')
  if (kdf.n !== 2 ** 15 || kdf.r !== 8 || kdf.p !== 1) throw new SignerError('unexpected keystore KDF parameters')
  const tid = d.trustee_id
  if (typeof tid !== 'number' || tid < 1 || tid > 5) throw new SignerError('keystore trustee id must be 1-5')
  const pub = b64d(String(d.public_b64), 32)
  if (keyId(pub) !== d.key_id) throw new SignerError('keystore key id does not match its public key (corrupted)')
  return {
    trustee_id: tid,
    public_b64: String(d.public_b64),
    key_id: String(d.key_id),
    authority_public_b64: typeof d.authority_public_b64 === 'string' ? d.authority_public_b64 : null,
    kdf,
    nonce_b64: String(d.nonce_b64),
    ciphertext_b64: String(d.ciphertext_b64),
  }
}

/** Decrypt the private key. Fails closed on a wrong passphrase or any modified byte (GCM tag + public-key check). */
export async function decryptKeystore(ks: Keystore, passphrase: string, onProgress?: (p: number) => void): Promise<Uint8Array> {
  if (passphrase.length < 12) throw new SignerError('passphrase must be at least 12 characters')
  const kek = await scryptAsync(enc.encode(passphrase), b64d(ks.kdf.salt_b64), {
    N: ks.kdf.n, r: ks.kdf.r, p: ks.kdf.p, dkLen: 32, maxmem: 64 * 1024 * 1024 + 4096, onProgress,
  })
  const aad = enc.encode(`${KEYSTORE_FORMAT}|${ks.trustee_id}|${ks.public_b64}`)
  let priv: Uint8Array
  try {
    priv = gcm(kek, b64d(ks.nonce_b64, 12), aad).decrypt(b64d(ks.ciphertext_b64))
  } catch {
    throw new SignerError('wrong passphrase or corrupted keystore')
  } finally {
    kek.fill(0)
  }
  if (priv.length !== 32 || b64e(ed25519.getPublicKey(priv)) !== ks.public_b64) {
    priv.fill(0)
    throw new SignerError('decrypted key does not match the keystore public key')
  }
  return priv
}

export interface Statement {
  exam_id: string
  merkle_root_sha256: string
  release_at: string
  num_assignments: number
}

/** trustee_signer.core.check_statement: commitment signed by the pinned authority key and matching the statement. */
export function checkStatement(ks: Keystore, statement: Statement, commitment: Record<string, unknown>): string[] {
  if (!ks.authority_public_b64) throw new SignerError('no pinned authority key in the keystore')
  const auth = b64d(ks.authority_public_b64, 32)
  if (commitment.signer_key_id !== keyId(auth)) throw new SignerError('assignment commitment NOT signed by the pinned authority key')
  const body: Record<string, unknown> = { ...commitment }
  delete body.signature_b64
  delete body.chain_tx_hash
  const msg = concat(domain('assignment-root'), enc.encode(canonicalJson(body)))
  let ok = false
  try {
    ok = ed25519.verify(b64d(String(commitment.signature_b64), 64), msg, auth)
  } catch {
    ok = false
  }
  if (!ok) throw new SignerError('assignment commitment signature is INVALID for the pinned authority key')
  const checks = ['assignment commitment signature valid (pinned authority key)']
  for (const k of ['exam_id', 'merkle_root_sha256', 'num_assignments'] as const) {
    if (statement[k] !== commitment[k]) throw new SignerError(`statement ${k} does not match the signed commitment`)
  }
  checks.push('statement exam, Merkle root and assignment count match the signed commitment')
  return checks
}

export interface TrusteeApproval {
  approval_id: string
  exam_id: string
  trustee_id: number
  decision: 'approve' | 'reject'
  statement_sha256: string
  signed_at: string
  trustee_key_id: string
  signature_b64: string
}

export function approvalStatementSha256(st: Statement, trusteeId: number, decision: 'approve' | 'reject'): string {
  const statement = {
    domain: 'ghost-paper/v1/trustee-approval',
    exam_id: st.exam_id,
    merkle_root_sha256: st.merkle_root_sha256,
    release_at: st.release_at,
    num_assignments: st.num_assignments,
    trustee_id: trusteeId,
    decision,
  }
  return hex(sha256(concat(domain('trustee-approval'), enc.encode(canonicalJson(statement)))))
}

/** trustee_signer.core.sign_approval. Wipes the private key (best effort) before returning. */
export function signApproval(ks: Keystore, priv: Uint8Array, st: Statement, decision: 'approve' | 'reject' = 'approve',
  now: Date = new Date()): TrusteeApproval {
  try {
    const sha = approvalStatementSha256(st, ks.trustee_id, decision)
    const sig = ed25519.sign(concat(domain('trustee-approval'), fromHex(sha)), priv)
    return {
      approval_id: `TA-${st.exam_id}-${ks.trustee_id}`,
      exam_id: st.exam_id,
      trustee_id: ks.trustee_id,
      decision,
      statement_sha256: sha,
      signed_at: now.toISOString().replace(/\.\d{3}Z$/, 'Z'),
      trustee_key_id: ks.key_id,
      signature_b64: b64e(sig),
    }
  } finally {
    priv.fill(0)
  }
}

/** What this browser can do; shown before import. */
export function signerCapabilities(): { ok: boolean; problems: string[] } {
  const problems: string[] = []
  if (typeof window !== 'undefined' && !window.isSecureContext) problems.push('this page is not a secure (trusted HTTPS) context: install the LAN CA on this device')
  if (typeof crypto === 'undefined' || typeof crypto.getRandomValues !== 'function') problems.push('no secure random number generator')
  if (typeof TextEncoder === 'undefined' || typeof atob === 'undefined') problems.push('browser too old (TextEncoder/atob missing)')
  return { ok: problems.length === 0, problems }
}
