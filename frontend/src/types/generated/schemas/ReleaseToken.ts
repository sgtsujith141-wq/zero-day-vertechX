/* eslint-disable */
/** AUTO-GENERATED from backend/schemas/json/ReleaseToken.v1.json */

export type CentreIndex = number
/**
 * Truncated SHA-256 of ReleaseContext
 */
export type ContextTagHex = string
export type ExamShortId = number
export type Flags = number
export type PaperIndex = number
/**
 * Unix seconds of T
 */
export type ReleaseEpoch = number
export type SchemaVersion = '1.2.0'
export type SchemaVersion1 = '1.2.0'
/**
 * 16-byte Shamir share
 */
export type ShareHex = string
export type TrusteeId = number
/**
 * @minItems 3
 * @maxItems 3
 */
export type Shares = TokenShare[]
export type TimeFactorHex = string
export type Version = number

/**
 * Compact offline release token (structured view).
 *
 * Binary layout (big-endian), 99 bytes raw / 132 bytes Base64:
 *   header 16 B : version u8 | flags u8 | exam_short u16 | centre_index u16 |
 *                 paper_index u16 | release_epoch u32 | context_tag 4 B
 *   shares 51 B : 3 x (trustee_id u8 | share 16 B)
 *   time   32 B : time-release factor
 * See backend/schemas/token_codec.py. Authenticity is NOT carried inline
 * (no room for a signature); each component is checked against the signed
 * commitments in the preloaded EncryptedPackage.
 */
export interface ReleaseToken {
  centre_index: CentreIndex
  context_tag_hex: ContextTagHex
  exam_short_id: ExamShortId
  flags?: Flags
  paper_index: PaperIndex
  release_epoch: ReleaseEpoch
  schema_version?: SchemaVersion
  shares: Shares
  time_factor_hex: TimeFactorHex
  version?: Version
}
export interface TokenShare {
  schema_version?: SchemaVersion1
  share_hex: ShareHex
  trustee_id: TrusteeId
}
