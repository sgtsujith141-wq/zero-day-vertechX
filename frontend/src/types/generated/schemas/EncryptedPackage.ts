/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/EncryptedPackage.v1.json */

export type Algorithm = 'AES-256-GCM'
/**
 * Ciphertext || 128-bit tag of a DistributedPaper
 */
export type CiphertextB64 = string
export type CiphertextSha256 = string
export type CentreId = string
export type ExamId = string
export type PackageId = string
export type PaperId = string
export type ReleaseAt = string
export type SchemaVersion = '1.0.0'
export type CreatedAt = string
/**
 * Encryptor's ephemeral X25519 public key; DH with centre credential and time-epoch key
 */
export type EphemeralX25519PublicB64 = string
export type HkdfSaltB64 = string
export type Kdf = 'HKDF-SHA256'
/**
 * 96-bit GCM nonce
 */
export type NonceB64 = string
export type SchemaVersion1 = '1.0.0'
/**
 * Ed25519 over canonical package minus signature
 */
export type SignatureB64 = string
export type SignerKeyId = string
/**
 * SHA-256 of the time service's X25519 epoch public key for T; the 32-byte time factor revealed at T is the matching private key
 */
export type TimeFactorCommitment = string

/**
 * DISTRIBUTABLE before T. Ciphertext + PUBLIC commitments, no key material.
 */
export interface EncryptedPackage {
  algorithm?: Algorithm
  ciphertext_b64: CiphertextB64
  ciphertext_sha256: CiphertextSha256
  context: ReleaseContext
  created_at: CreatedAt
  ephemeral_x25519_public_b64: EphemeralX25519PublicB64
  hkdf_salt_b64: HkdfSaltB64
  kdf?: Kdf
  nonce_b64: NonceB64
  schema_version?: SchemaVersion1
  signature_b64: SignatureB64
  signer_key_id: SignerKeyId
  time_factor_commitment: TimeFactorCommitment
  trustee_share_commitments: TrusteeShareCommitments
}
/**
 * Binding context. Used as AES-GCM associated data and HKDF info.
 */
export interface ReleaseContext {
  centre_id: CentreId
  exam_id: ExamId
  package_id: PackageId
  paper_id: PaperId
  release_at: ReleaseAt
  schema_version?: SchemaVersion
}
/**
 * trustee_id ('1'..'5') -> SHA-256 commitment to that trustee's share for this context
 */
export interface TrusteeShareCommitments {
  [k: string]: string
}
