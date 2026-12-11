/**
 * Live authentication.
 * - Institutional users: POST /api/v1/auth/login on the central API. The backend resolves the role; the
 *   selected user type is only a hint and a mismatch is rejected server-side (role_mismatch).
 * - Candidates: POST /local/v1/sessions on THIS centre's examination server with candidate id + PIN
 *   (verified against the signed roster in the centre bundle). Works with the central link disconnected.
 * Tokens live only in memory (zustand store, not persisted); logout revokes the central session.
 */
import { CENTRE_LOCAL_SESSION_PREFIX, centralFetch, localFetch } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'
import type { AuthPolicy, AuthSession, AuthUser, RoleId } from '@/types/generated/contracts'

interface LoginResponse {
  status: 'authenticated'
  user_id: string
  username: string
  display_name: string
  role: Exclude<RoleId, 'candidate' | 'super_admin'>
  assigned_exam_id: string | null
  assigned_centre_id: string | null
  assigned_setter_id: string | null
  assigned_trustee_number: 1 | 2 | 3 | 4 | 5 | null
  security_capabilities: string[]
  required_factors: string[]
  session: { session_id: string; access_token: string; issued_at: string; expires_at: string }
}

const LIVE_POLICY: AuthPolicy = {
  requiredFactors: ['password'],
  allowRecoveryCode: false,
  maxOtpAttempts: 0,
  otpTtlSeconds: 0,
  resendCooldownSeconds: 0,
  sessionTtlMinutes: 480,
  requireReauthForSensitive: true,
}

export async function liveInstitutionalLogin(
  identifier: string,
  password: string,
  roleHint: RoleId,
  centreHint?: string
): Promise<AuthSession> {
  const r = await centralFetch<LoginResponse>('/api/v1/auth/login', {
    method: 'POST',
    auth: false,
    body: {
      identifier: identifier.trim().toLowerCase(),
      password,
      selected_role_hint: roleHint,
      ...(roleHint === 'centre_admin' && centreHint ? { centre_id_hint: centreHint.trim().toUpperCase() } : {}),
    },
  })
  const user: AuthUser = {
    id: r.user_id,
    username: r.username,
    email: '',
    mobile: '',
    displayName: r.display_name,
    role: r.role,
    securityCapabilities: r.role === 'security_ops' ? ['forensics', 'audit'] : undefined,
    status: 'active',
    assignedCentreId: r.assigned_centre_id ?? undefined,
    assignedExamId: r.assigned_exam_id ?? undefined,
    assignedSetterId: r.assigned_setter_id ?? undefined,
    assignedTrusteeNumber: r.assigned_trustee_number ?? undefined,
    authPolicy: LIVE_POLICY,
    failedAttempts: 0,
  }
  const session: AuthSession = {
    sessionId: r.session.access_token, // bearer for every central call; memory only
    user,
    issuedAt: r.session.issued_at,
    expiresAt: r.session.expires_at,
    verifiedFactors: ['password'],
    isSimulated: false,
  }
  useAegisStore.getState().setSession(session)
  return session
}

/**
 * D055: on a centre host the superintendent signs in ONCE, to this centre's examination server (centre-local
 * account; HttpOnly SameSite=Strict cookie). Roster calls are proxied by the centre server to central as
 * centre-signed requests, so no central session is needed here.
 */
export async function liveCentreOperatorLogin(username: string, password: string): Promise<AuthSession> {
  const r = await localFetch<{ username: string; centre_id: string; exam_id: string; expires_at: string }>(
    '/local/v1/operator/login',
    { method: 'POST', body: { username: username.trim().toLowerCase(), password } }
  )
  const session: AuthSession = {
    sessionId: `${CENTRE_LOCAL_SESSION_PREFIX}${r.centre_id}`, // marker only; the credential is the HttpOnly cookie
    user: {
      id: `${r.centre_id}:${r.username}`,
      username: r.username,
      email: '',
      mobile: '',
      displayName: `Superintendent ${r.username} · centre ${r.centre_id}`,
      role: 'centre_admin',
      status: 'active',
      assignedCentreId: r.centre_id,
      assignedExamId: r.exam_id,
      authPolicy: LIVE_POLICY,
      failedAttempts: 0,
    },
    issuedAt: new Date().toISOString(),
    expiresAt: r.expires_at,
    verifiedFactors: ['password'],
    isSimulated: false,
  }
  useAegisStore.getState().setSession(session)
  return session
}

/** Survives a page reload on the SAME terminal: only the session id and candidate id (no PIN, no secret) are kept in
 * sessionStorage; the secret stays in the centre server's HttpOnly cookie and is re-checked before restoring. */
export const CANDIDATE_RESUME_KEY = 'gp:candidate-session'

function candidateSession(sessionId: string, candidateId: string, centreId: string): AuthSession {
  const id = candidateId.trim().toUpperCase()
  const now = new Date()
  return {
    sessionId, // local examination session id (centre server only)
    user: {
      id,
      username: id,
      email: '',
      mobile: '',
      displayName: `Candidate ${id}`,
      role: 'candidate',
      status: 'active',
      assignedCentreId: centreId,
      authPolicy: { ...LIVE_POLICY, requiredFactors: ['pin'], requireReauthForSensitive: false },
      failedAttempts: 0,
    },
    issuedAt: now.toISOString(),
    expiresAt: new Date(now.getTime() + 6 * 3600_000).toISOString(),
    verifiedFactors: ['pin'],
    isSimulated: false,
  }
}

export async function liveCandidateLogin(candidateId: string, pin: string, centreId: string): Promise<AuthSession> {
  const r = await localFetch<{ session_id: string; resumed: boolean }>('/local/v1/sessions', {
    method: 'POST',
    body: { candidate_id: candidateId.trim().toUpperCase(), pin: pin.trim() },
  })
  const session = candidateSession(r.session_id, candidateId, centreId)
  try {
    sessionStorage.setItem(CANDIDATE_RESUME_KEY, JSON.stringify({ sid: r.session_id, candidate_id: session.user.id, centre_id: centreId }))
  } catch {
    /* storage unavailable: reload then needs the PIN again */
  }
  useAegisStore.getState().setSession(session)
  return session
}

/** Called once at boot on a centre host. Restores the candidate session only if the centre server still accepts this
 * terminal's cookie for it (a newer login elsewhere, or a cleared cookie, means sign in again). */
export async function restoreCandidateSession(): Promise<boolean> {
  type Saved = { sid?: unknown; candidate_id?: unknown; centre_id?: unknown }
  const read = (): Saved | null => {
    try {
      return JSON.parse(sessionStorage.getItem(CANDIDATE_RESUME_KEY) ?? 'null') as Saved | null
    } catch {
      return null
    }
  }
  const saved = read()
  if (!saved || typeof saved.sid !== 'string' || typeof saved.candidate_id !== 'string') return false
  try {
    await localFetch(`/local/v1/sessions/${encodeURIComponent(saved.sid)}/paper`)
  } catch {
    sessionStorage.removeItem(CANDIDATE_RESUME_KEY)
    return false
  }
  useAegisStore.getState().setSession(candidateSession(saved.sid, saved.candidate_id, String(saved.centre_id ?? '')))
  return true
}

export async function liveLogout(): Promise<void> {
  const session = useAegisStore.getState().session
  try {
    sessionStorage.removeItem(CANDIDATE_RESUME_KEY)
  } catch {
    /* ignore */
  }
  if (session?.sessionId.startsWith(CENTRE_LOCAL_SESSION_PREFIX)) {
    try {
      await localFetch('/local/v1/operator/logout', { method: 'POST' })
    } catch {
      /* the cookie also expires on its own */
    }
    return
  }
  if (session && !session.isSimulated && session.user.role !== 'candidate') {
    try {
      await centralFetch('/api/v1/auth/logout', { method: 'POST' })
    } catch {
      /* the client clears its state regardless; the server session also expires on its own */
    }
  }
}
