import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Building2,
  CheckCircle2,
  FilePenLine,
  GraduationCap,
  KeyRound,
  Landmark,
  Lock,
  RefreshCw,
  Search,
  Users,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { ConnectionIndicator } from '@/components/shared/ConnectionIndicator'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Drawer } from '@/components/ui/Drawer'
import { Input } from '@/components/ui/Input'
import { GhostIdWorkspace } from '@/features/identity/GhostIdWorkspace'
import {
  getLandingRoute,
  ORDINARY_PORTAL_ROLES,
  ROLE_REGISTRY,
} from '@/security/permissions/registry'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { liveCandidateLogin, liveCentreOperatorLogin, liveInstitutionalLogin } from '@/services/live/auth'
import { describeError, localApiConfigured } from '@/services/live/liveApi'
import { expireMockOtpForTest } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'
import type { AuthMethod, AuthUser, OtpChallenge, RoleId } from '@/types/generated/contracts'

type AuthStep = 'role_select' | 'credentials' | 'factors' | 'recovery'

const ROLE_DEFAULT_IDENTIFIER: Record<RoleId, string> = {
  exam_authority: 'm.kulkarni',
  trustee: 'trustee.one',
  centre_admin: 'c001.admin',
  paper_setter: 'r.iyer',
  security_ops: 'sec.ops',
  candidate: 'CAND-2026-0042',
  super_admin: 's.deshmukh',
}

const ROLE_ICON: Record<RoleId, typeof Landmark> = {
  exam_authority: Landmark,
  trustee: KeyRound,
  centre_admin: Building2,
  paper_setter: FilePenLine,
  security_ops: Search,
  candidate: GraduationCap,
  super_admin: Lock,
}

export function LoginPortalPage({ maintenanceOnly = false }: { maintenanceOnly?: boolean }) {
  const navigate = useNavigate()
  const users = useAegisStore((s) => s.users)
  const appendAuditEvent = useAegisStore((s) => s.appendAuditEvent)
  const sessionExpiredFlag = useAegisStore((s) => s.sessionExpiredFlag)
  const runtime = getRuntimeConfig()
  const isLive = runtime.dataMode === 'live'
  const centreHost = isLive && localApiConfigured() // this page is served by a centre examination server
  // Demo directory, demo secrets and recovery codes exist only in mock mode; never in a live deployment.
  const showDemoControls = !isLive

  const [selectedRole, setSelectedRole] = useState<RoleId>(
    maintenanceOnly ? 'super_admin' : 'exam_authority'
  )
  const [step, setStep] = useState<AuthStep>(maintenanceOnly ? 'credentials' : 'role_select')
  const [identifier, setIdentifier] = useState(
    runtime.dataMode === 'live' ? '' : maintenanceOnly ? 's.deshmukh' : 'm.kulkarni'
  )
  const [centreCode, setCentreCode] = useState(runtime.centreId ?? (runtime.dataMode === 'live' ? '' : 'C001'))
  const [examCode, setExamCode] = useState('EX-DEMO2026')
  const [resolvedUser, setResolvedUser] = useState<AuthUser | null>(null)
  const [secret, setSecret] = useState(runtime.dataMode === 'live' ? '' : 'aegis-demo')
  const [verifiedFactors, setVerifiedFactors] = useState<AuthMethod[]>([])
  const [otpChallenge, setOtpChallenge] = useState<OtpChallenge | null>(null)
  const [otpInput, setOtpInput] = useState('')
  const [otpSecondsLeft, setOtpSecondsLeft] = useState(0)
  const [resendCooldown, setResendCooldown] = useState(0)
  const [recoveryCode, setRecoveryCode] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [directoryOpen, setDirectoryOpen] = useState(false)

  const ordinaryDirectoryUsers = users.filter((u) => u.role !== 'super_admin')

  function applyOtpChallenge(challenge: OtpChallenge) {
    setOtpChallenge(challenge)
    setOtpSecondsLeft(
      Math.max(0, Math.floor((new Date(challenge.expiresAt).getTime() - Date.now()) / 1000))
    )
    setResendCooldown(
      Math.max(0, Math.floor((new Date(challenge.resendAvailableAt).getTime() - Date.now()) / 1000))
    )
  }

  useEffect(() => {
    if (!otpChallenge) return
    const timer = window.setInterval(() => {
      const ttl = Math.max(
        0,
        Math.floor((new Date(otpChallenge.expiresAt).getTime() - Date.now()) / 1000)
      )
      const cd = Math.max(
        0,
        Math.floor((new Date(otpChallenge.resendAvailableAt).getTime() - Date.now()) / 1000)
      )
      setOtpSecondsLeft(ttl)
      setResendCooldown(cd)
    }, 500)
    return () => window.clearInterval(timer)
  }, [otpChallenge])

  function handleSelectRoleCard(role: RoleId) {
    setSelectedRole(role)
    setIdentifier(isLive ? '' : ROLE_DEFAULT_IDENTIFIER[role])
    setSecret(isLive ? '' : role === 'candidate' ? '4829' : 'aegis-demo')
    setResolvedUser(null)
    setError(null)
  }

  function handleProceedFromRole() {
    setError(null)
    setStep('credentials')
  }

  async function handleLiveLogin() {
    if (loading) return // no duplicate submissions
    setLoading(true)
    setError(null)
    try {
      if (!identifier.trim() || !secret) {
        setError('Enter your identifier and secret.')
        return
      }
      if (selectedRole === 'super_admin') {
        setError('The maintenance interface is not provisioned in this deployment.')
        return
      }
      const session =
        selectedRole === 'candidate'
          ? await liveCandidateLogin(identifier, secret, runtime.centreId ?? centreCode)
          : selectedRole === 'centre_admin' && centreHost
            ? await liveCentreOperatorLogin(identifier, secret) // D055: one sign-in, on this centre server
            : await liveInstitutionalLogin(identifier, secret, selectedRole, centreCode)
      navigate(getLandingRoute(session.user.role), { replace: true })
    } catch (err) {
      const code = (err as { backendCode?: string; status?: number }).backendCode
      const status = (err as { status?: number }).status
      setError(
        code === 'role_mismatch'
          ? 'Role mismatch rejected: this credential does not belong to the selected user type or centre.'
          : code === 'account_locked'
            ? 'Account temporarily locked after repeated failed attempts. Try again later or contact the Central Authority.'
            : code === 'invalid_credentials'
              ? 'Invalid credentials.'
              : selectedRole === 'candidate' && status === 403
                ? 'Invalid candidate ID or PIN for this centre.'
                : selectedRole === 'candidate' && status === 409
                  ? 'This centre has not staged its examination package yet. Ask the superintendent.'
                  : describeError(err)
      )
    } finally {
      setLoading(false)
    }
  }

  async function handleValidateCredentials() {
    if (isLive) return handleLiveLogin()
    setLoading(true)
    setError(null)
    try {
      const user = await getServices().auth.resolveAccount(identifier)
      if (user.role !== selectedRole) {
        appendAuditEvent(
          user.id,
          user.role,
          'role_mismatch_rejected',
          'authentication',
          selectedRole,
          'denied',
          `Role mismatch: ${user.username} (${ROLE_REGISTRY[user.role].label}) attempted login under ${ROLE_REGISTRY[selectedRole].label}.`
        )
        setError(
          `Role mismatch rejected: account "${user.username}" is assigned to ${ROLE_REGISTRY[user.role].label}, not ${ROLE_REGISTRY[selectedRole].label}. Change User Type to authenticate.`
        )
        return
      }
      if (
        selectedRole === 'centre_admin' &&
        user.assignedCentreId &&
        centreCode.trim().toUpperCase() !== user.assignedCentreId.toUpperCase()
      ) {
        setError(
          `Centre identifier mismatch: account "${user.username}" is bound to ${user.assignedCentreId}, not ${centreCode.trim().toUpperCase()}.`
        )
        return
      }

      const credRes = await getServices().auth.validateCredential(user.id, secret)
      if (!credRes.ok) {
        setError(
          credRes.remainingAttempts === 0
            ? 'Account locked after 5 failed attempts. Reset via Demo Panel or Account Recovery.'
            : `Invalid synthetic credential. ${credRes.remainingAttempts} attempt(s) remaining.`
        )
        return
      }

      setResolvedUser(user)
      const initialFactor: AuthMethod = selectedRole === 'candidate' ? 'pin' : 'password'
      const nextFactors: AuthMethod[] = [initialFactor]
      setVerifiedFactors(nextFactors)

      const remaining = user.authPolicy.requiredFactors.filter(
        (f) => f !== 'password' && f !== 'pin'
      )
      if (remaining.length === 0) {
        const session = await getServices().auth.completeLogin(user.id, nextFactors)
        navigate(getLandingRoute(session.user.role), { replace: true })
        return
      }
      if (remaining.includes('otp')) {
        const challenge = await getServices().otp.issueOtp(user.email)
        applyOtpChallenge(challenge)
      }
      setStep('factors')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to authenticate identity.')
    } finally {
      setLoading(false)
    }
  }

  async function handleIssueOtp() {
    if (!resolvedUser) return
    setError(null)
    const challenge = await getServices().otp.issueOtp(resolvedUser.email)
    applyOtpChallenge(challenge)
    setOtpInput('')
  }

  async function handleVerifyOtp() {
    if (!otpChallenge) return
    setLoading(true)
    setError(null)
    try {
      const res = await getServices().otp.verifyOtp(otpChallenge.challengeId, otpInput)
      if (!res.ok) {
        setError(res.reason ?? 'OTP verification failed.')
        return
      }
      await markFactorVerified('otp')
    } finally {
      setLoading(false)
    }
  }

  async function markFactorVerified(factor: AuthMethod) {
    if (!resolvedUser) return
    const next = Array.from(new Set([...verifiedFactors, factor]))
    setVerifiedFactors(next)
    const allSatisfied = resolvedUser.authPolicy.requiredFactors.every((f) => next.includes(f))
    if (allSatisfied) {
      const session = await getServices().auth.completeLogin(resolvedUser.id, next)
      navigate(getLandingRoute(session.user.role), { replace: true })
    }
  }

  async function handleRecoveryLogin() {
    setError(null)
    try {
      const targetUser = resolvedUser ?? (await getServices().auth.resolveAccount(identifier))
      if (targetUser.role !== selectedRole) {
        setError('Role mismatch rejected during recovery workflow.')
        return
      }
      if (recoveryCode.trim().toUpperCase() !== 'AEGIS-REC-2026') {
        setError('Invalid recovery code. Demonstration recovery code is AEGIS-REC-2026.')
        return
      }
      const session = await getServices().auth.completeLogin(targetUser.id, ['recovery_code'])
      navigate(getLandingRoute(session.user.role), { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Account recovery failed.')
    }
  }

  function selectDemoAccount(u: AuthUser) {
    setSelectedRole(u.role)
    setIdentifier(u.username)
    setCentreCode(u.assignedCentreId ?? 'C001')
    setExamCode(u.assignedExamId ?? 'EX-DEMO2026')
    setSecret(u.role === 'candidate' ? '4829' : 'aegis-demo')
    setResolvedUser(null)
    setError(null)
    setStep('credentials')
    setDirectoryOpen(false)
  }

  const progressIndex = step === 'role_select' ? 1 : step === 'credentials' ? 2 : 3
  const selectedRoleDef = ROLE_REGISTRY[selectedRole]

  return (
    <div className="relative flex min-h-screen flex-col justify-between bg-black px-4 py-6 text-white">
      <header className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-3 border-b border-white/15 pb-4">
        <div className="flex items-center gap-3">
          <span className="font-condensed text-lg font-bold tracking-[0.12em] uppercase">
            <span className="text-white">VERTEX</span>
            <span className="mx-1.5 text-[#A1A1AA]">/</span>
            <span className="text-[#FFD60A]">AEGIS</span>
          </span>
          <span className="hidden h-4 w-px bg-white/25 sm:inline-block" aria-hidden="true" />
          <span className="hidden font-mono-tech text-[11px] uppercase tracking-[0.14em] text-[#A1A1AA] sm:inline">
            GHOST PAPER · EXAMINATION SECURITY PLATFORM
          </span>
        </div>

        <div className="flex items-center gap-2">
          <SimulatedBadge label={runtime.dataMode === 'live' ? 'Live Auth' : 'Mock Auth Mode'} />
          {showDemoControls && !maintenanceOnly && (
            <Button size="sm" variant="outline" onClick={() => setDirectoryOpen(true)}>
              <Users className="h-3.5 w-3.5" />
              Demo Account Directory
            </Button>
          )}
        </div>
      </header>

      <main className="mx-auto my-8 w-full max-w-4xl">
        {sessionExpiredFlag && (
          <div className="mb-4 flex items-center gap-2 rounded-[10px] border border-[#FFD60A] bg-[#080809] px-3.5 py-2.5 text-xs text-[#FFD60A]">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>Your session expired. Authenticate again to continue.</span>
          </div>
        )}

        <section className="glass-panel p-6 sm:p-8">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <Badge tone="accent" mono>
              {maintenanceOnly ? 'MAINTENANCE AUTHENTICATION' : 'ACCESS PORTAL'}
            </Badge>
            <span className="font-mono-tech text-[11px] text-[#A1A1AA]">
              Step {progressIndex} of 3
            </span>
          </div>

          <h1 className="font-condensed text-2xl font-bold uppercase tracking-[0.06em] text-white">
            {step === 'role_select' && 'SELECT YOUR USER TYPE'}
            {step === 'credentials' && `${selectedRoleDef.label} Authentication`}
            {step === 'factors' && 'Complete Secondary Verification'}
            {step === 'recovery' && 'Account Recovery Workflow'}
          </h1>
          <p className="mt-1 text-xs text-[#A1A1AA]">
            Selecting a user type configures the authentication workflow only; permissions resolve strictly from the verified backend identity.
          </p>

          <div className="mt-4 grid w-full grid-cols-3 gap-1.5">
            {[1, 2, 3].map((idx) => (
              <div
                key={idx}
                className={`h-[3px] transition-colors ${
                  idx <= progressIndex ? 'bg-[#FFD60A]' : 'bg-white/15'
                }`}
              />
            ))}
          </div>

          {step === 'role_select' && (
            <div className="mt-6 space-y-5">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {ORDINARY_PORTAL_ROLES.map((roleId) => {
                  const def = ROLE_REGISTRY[roleId]
                  const Icon = ROLE_ICON[roleId]
                  const isSelected = selectedRole === roleId
                  return (
                    <button
                      key={roleId}
                      type="button"
                      onClick={() => handleSelectRoleCard(roleId)}
                      aria-pressed={isSelected}
                      className={`flex flex-col items-start justify-between rounded-[14px] border p-4 text-left transition-colors cursor-pointer ${
                        isSelected
                          ? 'border-[#FFD60A] bg-[#FFD60A]/10'
                          : 'border-white/20 bg-[#080809] hover:border-white/40'
                      }`}
                    >
                      <div className="flex w-full items-center justify-between gap-2">
                        <span
                          className={`inline-flex h-8 w-8 items-center justify-center rounded-[8px] border ${
                            isSelected
                              ? 'border-[#FFD60A] bg-[#FFD60A] text-[#0B0B0C]'
                              : 'border-white/20 bg-black text-[#FFD60A]'
                          }`}
                        >
                          <Icon className="h-4 w-4" />
                        </span>
                        {isSelected && (
                          <span className="font-mono-tech text-[10px] uppercase tracking-[0.08em] text-[#FFD60A]">
                            SELECTED
                          </span>
                        )}
                      </div>
                      <div className="mt-3">
                        <p className="font-condensed text-base font-semibold tracking-wide text-white">
                          {def.label}
                        </p>
                        <p className="mt-1 text-xs leading-relaxed text-[#A1A1AA]">
                          {def.description}
                        </p>
                      </div>
                    </button>
                  )
                })}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/15 pt-4">
                {showDemoControls ? (
                  <button
                    type="button"
                    onClick={() => setDirectoryOpen(true)}
                    className="text-xs text-[#FFD60A] hover:underline cursor-pointer"
                  >
                    Browse 6-role Demo Account Directory →
                  </button>
                ) : (
                  <span className="text-xs text-[#A1A1AA]">
                    Authorized institutional credentials required.
                  </span>
                )}
                <Button variant="primary" onClick={handleProceedFromRole}>
                  Continue as {selectedRoleDef.label}
                  <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          )}

          {step === 'credentials' && (
            <div className="mt-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-[10px] border border-white/20 bg-[#080809] px-3.5 py-2.5 text-xs">
                <div>
                  <span className="font-mono-tech text-[10px] uppercase tracking-[0.08em] text-[#A1A1AA]">
                    Selected User Type
                  </span>
                  <p className="font-semibold text-[#FFD60A]">{selectedRoleDef.label}</p>
                </div>
                {!maintenanceOnly && (
                  <Button
                    size="xs"
                    variant="secondary"
                    onClick={() => {
                      setError(null)
                      setStep('role_select')
                    }}
                  >
                    <ArrowLeft className="h-3 w-3" />
                    Change User Type
                  </Button>
                )}
              </div>

              {selectedRole === 'centre_admin' && centreHost && (
                <ConnectionIndicator
                  label="Centre examination server"
                  status="online"
                  detail={`centre ${runtime.centreId ?? ''} (this host) · sign in with your centre superintendent account`}
                />
              )}
              {selectedRole === 'centre_admin' && !centreHost && (
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-[#E3E5E8]">
                    Registered Centre Identifier
                  </label>
                  <Input
                    value={centreCode}
                    onChange={(e) => setCentreCode(e.target.value)}
                    placeholder="e.g. C001"
                    className="font-mono-tech"
                  />
                </div>
              )}

              {selectedRole === 'candidate' && (
                <div className="space-y-3">
                  <ConnectionIndicator
                    label="Local Examination Server"
                    status={isLive ? (localApiConfigured() ? 'online' : 'unavailable') : 'simulated'}
                    detail={isLive ? (localApiConfigured() ? `centre ${runtime.centreId ?? ''} (this host)` : 'not on this host') : runtime.apiBaseUrl}
                  />
                  {!isLive && (<div>
                    <label className="mb-1.5 block text-xs font-medium text-[#E3E5E8]">
                      Examination Identifier
                    </label>
                    <Input
                      value={examCode}
                      onChange={(e) => setExamCode(e.target.value)}
                      placeholder="e.g. EX-DEMO2026"
                      className="font-mono-tech"
                    />
                  </div>)}
                </div>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#E3E5E8]">
                  {selectedRole === 'candidate'
                    ? 'Candidate ID'
                    : 'Registered Identifier (Username, Email, or Mobile)'}
                </label>
                <Input
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder={isLive ? (selectedRole === 'candidate' ? 'Candidate ID' : 'username') : ROLE_DEFAULT_IDENTIFIER[selectedRole]}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleValidateCredentials()
                  }}
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#E3E5E8]">
                  {selectedRole === 'candidate'
                    ? isLive ? 'Candidate PIN (from admit card)' : 'Candidate PIN (demo: 4829)'
                    : isLive ? 'Password' : 'Password / Passphrase (demo: aegis-demo)'}
                </label>
                <Input
                  type="password"
                  value={secret}
                  onChange={(e) => setSecret(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleValidateCredentials()
                  }}
                />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
                {isLive ? (
                  <span className="text-[11px] text-[#A1A1AA]">
                    {selectedRole === 'candidate'
                      ? 'Verified by this centre\'s examination server'
                      : 'Verified by the central authority (password only; no second factor configured)'}
                  </span>
                ) : selectedRole !== 'candidate' ? (
                  <button
                    type="button"
                    onClick={() => {
                      setError(null)
                      setStep('recovery')
                    }}
                    className="text-xs text-[#A1A1AA] hover:text-white cursor-pointer"
                  >
                    Use recovery code
                  </button>
                ) : (
                  <span className="text-[11px] text-[#A1A1AA]">
                    Candidate PIN authentication via local examination server
                  </span>
                )}
                <Button variant="primary" loading={loading} onClick={handleValidateCredentials}>
                  <Lock className="h-3.5 w-3.5" />
                  Verify Credential
                </Button>
              </div>
            </div>
          )}

          {step === 'factors' && resolvedUser && (
            <div className="mt-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  {resolvedUser.authPolicy.requiredFactors.map((factor) => {
                    const done = verifiedFactors.includes(factor)
                    return (
                      <Badge key={factor} tone={done ? 'success' : 'neutral'} mono>
                        {done && <CheckCircle2 className="h-3 w-3" />}
                        {factor}
                      </Badge>
                    )
                  })}
                </div>
                <Button size="xs" variant="secondary" onClick={() => setStep('credentials')}>
                  Back
                </Button>
              </div>

              {resolvedUser.authPolicy.requiredFactors.includes('otp') &&
                !verifiedFactors.includes('otp') && (
                  <div className="space-y-3 rounded-[10px] border border-white/20 bg-[#080809] p-4">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-white">
                        OTP Verification ({otpChallenge?.maskedDestination})
                      </span>
                      <span className="font-mono-tech text-[11px] text-[#E3E5E8]">
                        Expires in {otpSecondsLeft}s
                      </span>
                    </div>

                    {otpChallenge && (
                      <div className="rounded border border-[#FFD60A]/40 bg-[#FFD60A]/10 px-2.5 py-1.5 font-mono-tech text-xs text-[#FFD60A]">
                        Development-only OTP: <strong>{otpChallenge.demoCode}</strong>
                      </div>
                    )}

                    <div className="flex gap-2">
                      <Input
                        value={otpInput}
                        onChange={(e) => setOtpInput(e.target.value)}
                        placeholder="Enter 6-digit OTP"
                        className="font-mono-tech"
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') handleVerifyOtp()
                        }}
                      />
                      <Button
                        size="sm"
                        variant="primary"
                        loading={loading}
                        disabled={
                          !otpChallenge ||
                          otpChallenge.attemptsRemaining <= 0 ||
                          otpSecondsLeft <= 0
                        }
                        onClick={handleVerifyOtp}
                      >
                        Verify OTP
                      </Button>
                    </div>

                    <div className="flex items-center justify-between text-[11px] text-[#A1A1AA]">
                      <span>Attempts left: {otpChallenge?.attemptsRemaining ?? 0}</span>
                      <div className="flex items-center gap-3">
                        {otpChallenge && otpSecondsLeft > 0 && (
                          <button
                            type="button"
                            onClick={() => {
                              expireMockOtpForTest(otpChallenge.challengeId)
                              setOtpChallenge({
                                ...otpChallenge,
                                expiresAt: new Date(Date.now() - 1000).toISOString(),
                              })
                              setOtpSecondsLeft(0)
                            }}
                            className="text-[#A1A1AA] hover:text-[#FFD60A] cursor-pointer"
                          >
                            Simulate Expiry
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={resendCooldown > 0}
                          onClick={handleIssueOtp}
                          className="inline-flex items-center gap-1 text-[#FFD60A] disabled:opacity-40 cursor-pointer"
                        >
                          <RefreshCw className="h-3 w-3" />
                          {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : 'Resend OTP'}
                        </button>
                      </div>
                    </div>
                  </div>
                )}

              {resolvedUser.authPolicy.requiredFactors.includes('aadhaar_sim') &&
                !verifiedFactors.includes('aadhaar_sim') && (
                  <GhostIdWorkspace
                    embedded
                    userId={resolvedUser.id}
                    syntheticAadhaarRef={resolvedUser.syntheticAadhaarRef}
                    defaultTab="aadhaar"
                    onVerified={(method) => markFactorVerified(method)}
                  />
                )}
            </div>
          )}

          {step === 'recovery' && (
            <div className="mt-6 space-y-3">
              <p className="text-xs text-[#E3E5E8]">
                Enter synthetic backup recovery code for{' '}
                <strong className="text-white">{identifier}</strong> (demo:{' '}
                <code className="font-mono-tech">AEGIS-REC-2026</code>).
              </p>
              <Input
                value={recoveryCode}
                onChange={(e) => setRecoveryCode(e.target.value)}
                placeholder="AEGIS-REC-2026"
                className="font-mono-tech"
              />
              <div className="flex justify-between">
                <Button size="sm" variant="secondary" onClick={() => setStep('credentials')}>
                  Back
                </Button>
                <Button size="sm" variant="primary" onClick={handleRecoveryLogin}>
                  Authenticate with Recovery Code
                </Button>
              </div>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="mt-4 rounded-[8px] border border-white/40 bg-white/10 px-3.5 py-2.5 text-xs text-white"
            >
              {error}
            </div>
          )}
        </section>
      </main>

      <footer className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-2 border-t border-white/15 pt-3 text-[11px] text-[#A1A1AA]">
        <span>Team Zero-Day · VerteX AEGIS Ghost Paper</span>
        <span>
          Client-side role checks are non-authoritative; backend enforcement applies in live mode.
        </span>
      </footer>

      {showDemoControls && (
        <Drawer
          open={directoryOpen}
          onClose={() => setDirectoryOpen(false)}
          title="Synthetic Demonstration Account Directory"
          subtitle="Six visible user types (demo password: aegis-demo; Candidate PIN: 4829). Disabled in production mode."
        >
          <div className="space-y-2">
            {ordinaryDirectoryUsers.map((u) => {
              const def = ROLE_REGISTRY[u.role]
              return (
                <div
                  key={u.id}
                  className="flex items-center justify-between gap-3 rounded-[8px] border border-white/20 bg-[#080809] p-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-xs font-semibold text-white">
                        {u.displayName}
                      </span>
                      <Badge tone="accent">{def.shortLabel}</Badge>
                    </div>
                    <p className="mt-0.5 font-mono-tech text-[11px] text-[#A1A1AA]">
                      {u.username} · Factors: {u.authPolicy.requiredFactors.join(', ')}
                    </p>
                  </div>
                  <Button size="xs" variant="primary" onClick={() => selectDemoAccount(u)}>
                    Use Account
                  </Button>
                </div>
              )
            })}
          </div>
        </Drawer>
      )}
    </div>
  )
}
