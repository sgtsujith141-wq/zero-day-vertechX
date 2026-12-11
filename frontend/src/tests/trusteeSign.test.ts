// @vitest-environment node
/** D062: browser trustee signing is byte-compatible with trustee_signer (Python CLI). Fixture keys are TEST-ONLY. */
import { describe, expect, it } from 'vitest'
import {
  SignerError, approvalStatementSha256, checkStatement, decryptKeystore, parseKeystore, signApproval, type Statement,
} from '@/services/live/trusteeSign'

import fixture from '../../../tests/release/fixtures/trustee_interop.json'

const F = fixture as unknown as {
  passphrase: string; commitment: Record<string, unknown>; statement: Statement
  keystore_t4: Record<string, unknown>; keystore_t2: Record<string, unknown>
  cli_approval_t4: Record<string, unknown>; expected_sha_t4: string
}
const ks4 = () => parseKeystore(JSON.stringify(F.keystore_t4))

describe('browser trustee signer', () => {
  it('reproduces the CLI approval byte for byte (same statement hash, same Ed25519 signature)', async () => {
    const ks = ks4()
    const priv = await decryptKeystore(ks, F.passphrase)
    const a = signApproval(ks, priv, F.statement, 'approve')
    expect(a.statement_sha256).toBe(F.expected_sha_t4)
    expect(a.signature_b64).toBe(F.cli_approval_t4.signature_b64)
    expect(a.trustee_key_id).toBe(F.cli_approval_t4.trustee_key_id)
    expect(a.approval_id).toBe(F.cli_approval_t4.approval_id)
    expect(priv.every((b) => b === 0)).toBe(true) // wiped after signing
  }, 30_000)

  it('verifies the authority-signed commitment with the pinned key', () => {
    expect(checkStatement(ks4(), F.statement, F.commitment)).toHaveLength(2)
  })

  it('rejects a wrong passphrase', async () => {
    await expect(decryptKeystore(ks4(), 'definitely-the-wrong-passphrase')).rejects.toThrow(/wrong passphrase or corrupted/)
  }, 30_000)

  it('rejects a corrupted keystore (ciphertext byte flipped, or key id mismatch)', async () => {
    const bad = { ...F.keystore_t4 } as Record<string, string>
    const ct = atob(bad.ciphertext_b64!)
    bad.ciphertext_b64 = btoa(String.fromCharCode(ct.charCodeAt(0) ^ 1) + ct.slice(1))
    await expect(decryptKeystore(parseKeystore(JSON.stringify(bad)), F.passphrase)).rejects.toThrow(SignerError)
    expect(() => parseKeystore(JSON.stringify({ ...F.keystore_t4, key_id: '0000000000000000' }))).toThrow(/key id/)
    expect(() => parseKeystore('{"format":"something-else"}')).toThrow(/not a GhostPaper/)
  }, 30_000)

  it('a different trustee keystore yields that trustee identity, not T4 (dashboard refuses the mismatch)', () => {
    expect(parseKeystore(JSON.stringify(F.keystore_t2)).trustee_id).toBe(2)
  })

  it('rejects a commitment for another exam / root, or one not signed by the pinned authority', () => {
    expect(() => checkStatement(ks4(), { ...F.statement, exam_id: 'EX-OTHER' }, F.commitment)).toThrow(/exam_id/)
    expect(() => checkStatement(ks4(), { ...F.statement, merkle_root_sha256: 'cd'.repeat(32) }, F.commitment)).toThrow(/merkle_root/)
    expect(() => checkStatement(ks4(), F.statement, { ...F.commitment, merkle_root_sha256: 'cd'.repeat(32) })).toThrow(/INVALID/)
    expect(() => checkStatement(ks4(), F.statement, { ...F.commitment, signer_key_id: 'ffffffffffffffff' })).toThrow(/pinned authority/)
  })

  it('statement hash binds exam, T, trustee and decision', () => {
    const base = approvalStatementSha256(F.statement, 4, 'approve')
    expect(approvalStatementSha256({ ...F.statement, release_at: '2026-12-11T06:44:00Z' }, 4, 'approve')).not.toBe(base)
    expect(approvalStatementSha256(F.statement, 3, 'approve')).not.toBe(base)
    expect(approvalStatementSha256(F.statement, 4, 'reject')).not.toBe(base)
  })
})
