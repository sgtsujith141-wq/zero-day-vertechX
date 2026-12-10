/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/Centre.v1.json */

export type CentreId = string
export type ConnectivityStatus = 'online' | 'offline'
/**
 * SHA-256 commitment to the centre credential
 */
export type CredentialCommitment = string
/**
 * 32-byte Ed25519 public key of the local exam server
 */
export type Ed25519VerifyKeyB64 = string
export type Name = string
export type Region = string
export type SchemaVersion = '1.0.0'
/**
 * 32-byte X25519 public key
 */
export type X25519PublicKeyB64 = string

/**
 * PUBLIC centre registry entry. Holds public keys only, never secrets.
 */
export interface Centre {
  centre_id: CentreId
  connectivity_at_release: ConnectivityStatus
  credential_commitment: CredentialCommitment
  ed25519_verify_key_b64: Ed25519VerifyKeyB64
  name: Name
  region: Region
  schema_version?: SchemaVersion
  x25519_public_key_b64: X25519PublicKeyB64
}
