export interface WebAuthnCapabilities {
  supported: boolean
  platformAuthenticatorAvailable: boolean
  cannotVerifySpecificBiometricType: true
  requiresServerSignatureVerification: true
  noRawBiometricsExposed: true
  note: string
}

export interface AuthChallenge {
  challengeId: string
  userId: string
  challengeBytes: Uint8Array
  issuedAtMs: number
  expiresAtMs: number
}

export interface WebAuthnHarnessResult {
  ok: boolean
  status:
    | 'verified_local_harness'
    | 'challenge_expired'
    | 'cancelled'
    | 'unsupported'
    | 'failed'
  credentialId?: string
  note: string
  requiresServerVerification: true
}

/**
 * WebAuthn / Platform Authenticator discovery and local test harness.
 * Explicitly notes that browser WebAuthn cannot determine whether the OS used
 * a fingerprint, face unlock, or PIN, and production verification requires
 * Member 1 server-side signature validation over the challenge.
 */
export class WebAuthnHarness {
  private activeChallenge: AuthChallenge | null = null
  private registeredCredentialIds = new Map<string, Uint8Array>()

  async discoverCapabilities(): Promise<WebAuthnCapabilities> {
    const supported =
      typeof window !== 'undefined' &&
      typeof window.PublicKeyCredential !== 'undefined' &&
      typeof navigator !== 'undefined' &&
      Boolean(navigator.credentials)

    let platformAvailable = false
    if (
      supported &&
      typeof window.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable === 'function'
    ) {
      try {
        platformAvailable =
          await window.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable()
      } catch {
        platformAvailable = false
      }
    }

    return {
      supported,
      platformAuthenticatorAvailable: platformAvailable,
      cannotVerifySpecificBiometricType: true,
      requiresServerSignatureVerification: true,
      noRawBiometricsExposed: true,
      note: supported
        ? 'Platform authenticator may use fingerprint, face, or OS PIN; signature must be verified server-side.'
        : 'WebAuthn PublicKeyCredential API unavailable in this runtime.',
    }
  }

  issueChallenge(userId: string, ttlMs = 120_000): AuthChallenge {
    const bytes = new Uint8Array(32)
    if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
      crypto.getRandomValues(bytes)
    } else {
      for (let i = 0; i < bytes.length; i += 1) bytes[i] = (i * 17 + userId.length) % 256
    }
    const now = Date.now()
    const challenge: AuthChallenge = {
      challengeId: `WEBAUTHN-${now}`,
      userId,
      challengeBytes: bytes,
      issuedAtMs: now,
      expiresAtMs: now + ttlMs,
    }
    this.activeChallenge = challenge
    return challenge
  }

  async registerLocalCredential(userId: string, displayName: string): Promise<WebAuthnHarnessResult> {
    const caps = await this.discoverCapabilities()
    if (!caps.supported) {
      return {
        ok: false,
        status: 'unsupported',
        note: caps.note,
        requiresServerVerification: true,
      }
    }

    const challenge = this.issueChallenge(userId)
    try {
      const cred = (await navigator.credentials.create({
        publicKey: {
          challenge: challenge.challengeBytes as BufferSource,
          rp: { name: 'VerteX AEGIS Local Harness' },
          user: {
            id: new TextEncoder().encode(userId),
            name: userId,
            displayName,
          },
          pubKeyCredParams: [{ alg: -7, type: 'public-key' }],
          authenticatorSelection: { userVerification: 'required' },
          timeout: 60_000,
        },
      })) as PublicKeyCredential | null

      if (!cred) {
        return {
          ok: false,
          status: 'failed',
          note: 'Credential creation returned null.',
          requiresServerVerification: true,
        }
      }
      this.registeredCredentialIds.set(userId, new Uint8Array(cred.rawId))
      return {
        ok: true,
        status: 'verified_local_harness',
        credentialId: cred.id,
        note: 'Local WebAuthn credential registered (server attestation pending M1 endpoint).',
        requiresServerVerification: true,
      }
    } catch (err) {
      const cancelled = err instanceof DOMException && err.name === 'NotAllowedError'
      return {
        ok: false,
        status: cancelled ? 'cancelled' : 'failed',
        note: err instanceof Error ? err.message : 'WebAuthn registration failed.',
        requiresServerVerification: true,
      }
    }
  }

  async authenticateWithChallenge(
    challenge: AuthChallenge,
    nowMs = Date.now()
  ): Promise<WebAuthnHarnessResult> {
    if (!this.activeChallenge || this.activeChallenge.challengeId !== challenge.challengeId) {
      return {
        ok: false,
        status: 'failed',
        note: 'Challenge mismatch or already consumed.',
        requiresServerVerification: true,
      }
    }
    if (nowMs > challenge.expiresAtMs) {
      this.activeChallenge = null
      return {
        ok: false,
        status: 'challenge_expired',
        note: 'Authentication challenge expired before completion.',
        requiresServerVerification: true,
      }
    }

    const caps = await this.discoverCapabilities()
    if (!caps.supported) {
      return {
        ok: false,
        status: 'unsupported',
        note: caps.note,
        requiresServerVerification: true,
      }
    }

    const rawId = this.registeredCredentialIds.get(challenge.userId)
    try {
      const assertion = (await navigator.credentials.get({
        publicKey: {
          challenge: challenge.challengeBytes as BufferSource,
          allowCredentials: rawId ? [{ id: rawId as BufferSource, type: 'public-key' }] : undefined,
          userVerification: 'required',
          timeout: 60_000,
        },
      })) as PublicKeyCredential | null

      this.activeChallenge = null
      if (!assertion) {
        return {
          ok: false,
          status: 'failed',
          note: 'Authenticator returned no assertion.',
          requiresServerVerification: true,
        }
      }
      return {
        ok: true,
        status: 'verified_local_harness',
        credentialId: assertion.id,
        note: 'Local assertion obtained; server signature verification required in production.',
        requiresServerVerification: true,
      }
    } catch (err) {
      this.activeChallenge = null
      const cancelled = err instanceof DOMException && err.name === 'NotAllowedError'
      return {
        ok: false,
        status: cancelled ? 'cancelled' : 'failed',
        note: err instanceof Error ? err.message : 'WebAuthn assertion failed.',
        requiresServerVerification: true,
      }
    }
  }
}
