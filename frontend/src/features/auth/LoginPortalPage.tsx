import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  KeyRound,
  Lock,
  RefreshCw,
  Shield,
  Users,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Drawer } from '@/components/ui/Drawer'
import { Input } from '@/components/ui/Input'
import { GhostIdWorkspace } from '@/features/identity/GhostIdWorkspace'
import { getLandingRoute, ROLE_REGISTRY } from '@/security/permissions/registry'
import { getServices } from '@/services/factory'
import { expireMockOtpForTest } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'
import type { AuthMethod, AuthUser, OtpChallenge } from '@/types/generated/contracts'

type AuthStep = 'identifier' | 'credential' | 'factors' | 'recovery'

export function LoginPortalPage() {
  const navigate = useNavigate()
  const users = useAegisStore((s) => s.users)
  const sessionExpiredFlag = useAegisStore((s) => s.sessionExpiredFlag)

  const [step, setStep] = useState<AuthStep>('identifier')
  const [identifier, setIdentifier] = useState('m.kulkarni')
  const [resolvedUser, setResolvedUser] = useState<AuthUser | null>(null)
  const [secret, setSecret] = useState('aegis-demo')
  const [verifiedFactors, setVerifiedFactors] = useState<AuthMethod[]>([])
  const [otpChallenge, setOtpChallenge] = useState<OtpChallenge | null>(null)
  const [otpInput, setOtpInput] = useState('')
  const [otpSecondsLeft, setOtpSecondsLeft] = useState(0)
  const [resendCooldown, setResendCooldown] = useState(0)
  const [recoveryCode, setRecoveryCode] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [directoryOpen, setDirectoryOpen] = useState(false)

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
      const ttl = Math.max(0, Math.floor((new Date(otpChallenge.expiresAt).getTime() - Date.now()) / 1000))
      const cd = Math.max(0, Math.floor((new Date(otpChallenge.resendAvailableAt).getTime() - Date.now()) / 1000))
      setOtpSecondsLeft(ttl)
      setResendCooldown(cd)
    }, 500)
    return () => window.clearInterval(timer)
  }, [otpChallenge])

  async function handleResolveIdentifier() {
    setLoading(true)
    setError(null)
    try {
      const user = await getServices().auth.resolveAccount(identifier)
      setResolvedUser(user)
      setVerifiedFactors([])
      setOtpChallenge(null)
      setStep('credential')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to resolve account.')
    } finally {
      setLoading(false)
    }
  }

  async function handleValidateCredential() {
    if (!resolvedUser) return
    setLoading(true)
    setError(null)
    try {
      const res = await getServices().auth.validateCredential(resolvedUser.id, secret)
      if (!res.ok) {
        setError(
          res.remainingAttempts === 0
            ? 'Account locked after 5 failed attempts. Reset via Demo Panel or Account Recovery.'
            : `Invalid synthetic credential. ${res.remainingAttempts} attempt(s) remaining.`
        )
        return
      }
      const nextFactors: AuthMethod[] = ['password']
      setVerifiedFactors(nextFactors)

      const remaining = resolvedUser.authPolicy.requiredFactors.filter((f) => f !== 'password')
      if (remaining.length === 0) {
        const session = await getServices().auth.completeLogin(resolvedUser.id, nextFactors)
        navigate(getLandingRoute(session.user.role), { replace: true })
        return
      }
      if (remaining.includes('otp')) {
        const challenge = await getServices().otp.issueOtp(resolvedUser.email)
        applyOtpChallenge(challenge)
      }
      setStep('factors')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Credential validation failed.')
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
      markFactorVerified('otp')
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
    if (!resolvedUser) return
    if (recoveryCode.trim().toUpperCase() !== 'AEGIS-REC-2026') {
      setError('Invalid recovery code. Demonstration recovery code is AEGIS-REC-2026.')
      return
    }
    const session = await getServices().auth.completeLogin(resolvedUser.id, ['recovery_code'])
    navigate(getLandingRoute(session.user.role), { replace: true })
  }

  function selectDemoAccount(u: AuthUser) {
    setIdentifier(u.username)
    setSecret('aegis-demo')
    setResolvedUser(null)
    setError(null)
    setStep('identifier')
    setDirectoryOpen(false)
  }

  const progressIndex = step === 'identifier' ? 1 : step === 'credential' ? 2 : 3

  return (
    <div className="aegis-tech-grid relative flex min-h-screen flex-col justify-between bg-[var(--aegis-bg-app)] px-4 py-6">
      {/* Top status bar */}
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between border-b border-[var(--aegis-border)] pb-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-[6px] border border-[#FF6B2B]/40 bg-[#FF6B2B]/10 text-[#FF6B2B]">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <span className="font-display text-sm font-bold tracking-tight text-[var(--aegis-text-primary)]">
              VerteX AEGIS
            </span>
            <span className="ml-2 text-xs text-[var(--aegis-text-secondary)]">
              Examination Integrity. From Source to Session.
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <SimulatedBadge label="Development Mode · Mock Auth" />
          <Button size="sm" variant="outline" onClick={() => setDirectoryOpen(true)}>
            <Users className="h-3.5 w-3.5" />
            Demo Account Directory
          </Button>
        </div>
      </header>

      {/* Main Two-Panel Portal */}
      <main className="mx-auto my-6 grid w-full max-w-5xl gap-0 overflow-hidden rounded-[10px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] shadow-2xl lg:grid-cols-[1.05fr_1fr]">
        {/* Left Identity & Security Architecture Panel */}
        <section className="aegis-tech-grid relative hidden flex-col justify-between border-r border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-8 lg:flex">
          <div className="space-y-6">
            <div className="flex items-center gap-3">
              <svg
                width="40"
                height="40"
                viewBox="0 0 40 40"
                fill="none"
                aria-hidden="true"
                className="shrink-0"
              >
                <path
                  d="M20 3L35 9V19C35 28.2 28.6 35.7 20 38C11.4 35.7 5 28.2 5 19V9L20 3Z"
                  stroke="#FF6B2B"
                  strokeWidth="1.75"
                  fill="rgba(45, 212, 191, 0.08)"
                />
                <path
                  d="M20 9L29 13V19.5C29 25.3 25.1 30.2 20 31.8C14.9 30.2 11 25.3 11 19.5V13L20 9Z"
                  stroke="#38BDF8"
                  strokeWidth="1.25"
                />
                <circle cx="20" cy="20" r="3" fill="#FF6B2B" />
              </svg>
              <div>
                <p className="font-display text-lg font-bold tracking-tight text-[var(--aegis-text-primary)]">
                  VerteX AEGIS
                </p>
                <p className="text-xs text-[var(--aegis-text-secondary)]">
                  Examination Integrity. From Source to Session.
                </p>
              </div>
            </div>

            <p className="text-sm leading-relaxed text-[var(--aegis-text-secondary)]">
              Cryptographically verifiable paper distribution, policy-driven access control, and
              probabilistic leak attribution for high-stakes national assessments.
            </p>

            <div className="space-y-3 pt-2">
              <div className="border-l-2 border-[#FF6B2B] pl-3">
                <p className="text-xs font-semibold text-[var(--aegis-text-primary)]">
                  Identity Resolution
                </p>
                <p className="text-xs text-[var(--aegis-text-muted)]">
                  Role and data scope resolve strictly from authenticated identity — never client-selected.
                </p>
              </div>
              <div className="border-l-2 border-[#38BDF8] pl-3">
                <p className="text-xs font-semibold text-[var(--aegis-text-primary)]">
                  Device &amp; Session Trust
                </p>
                <p className="text-xs text-[var(--aegis-text-muted)]">
                  Policy-enforced OTP, simulated biometrics, and step-up reauthentication for privileged actions.
                </p>
              </div>
              <div className="border-l-2 border-[var(--aegis-border)] pl-3">
                <p className="text-xs font-semibold text-[var(--aegis-text-primary)]">
                  Least-Privilege Isolation
                </p>
                <p className="text-xs text-[var(--aegis-text-muted)]">
                  Centre administrators, paper setters, trustees, and candidates see strictly scoped projections.
                </p>
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between border-t border-[var(--aegis-border)] pt-4 text-[11px] text-[var(--aegis-text-muted)]">
            <span className="font-mono-tech">SCHEMA v1.0.0 · MOCK ADAPTER</span>
            <span>No external auth or PII stored</span>
          </div>
        </section>

        {/* Right Authentication Form Panel */}
        <section className="flex flex-col justify-center p-6 sm:p-8">
          {sessionExpiredFlag && (
            <div className="mb-4 flex items-center gap-2 rounded-[6px] border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-3.5 py-2.5 text-xs text-[#FBBF24]">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>Your simulated session expired. Please authenticate again.</span>
            </div>
          )}

          <Card className="border-0 bg-transparent shadow-none">
          <CardHeader className="flex-col items-start gap-2">
            <div className="flex w-full items-center justify-between">
              <Badge tone="intel" mono>
                AEGIS ACCESS PORTAL
              </Badge>
              <span className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
                Step {progressIndex} of 3
              </span>
            </div>
            <CardTitle className="font-display text-lg">
              {step === 'identifier' && 'Identify Registered Account'}
              {step === 'credential' && 'Verify Primary Credential'}
              {step === 'factors' && 'Complete Role Security Policy'}
              {step === 'recovery' && 'Account Recovery Workflow'}
            </CardTitle>
            <CardDescription>
              Role and permissions are resolved strictly from your authenticated synthetic identity.
            </CardDescription>

            {/* Progress bar */}
            <div className="mt-1 grid w-full grid-cols-3 gap-1.5">
              {[1, 2, 3].map((idx) => (
                <div
                  key={idx}
                  className={`h-1 rounded-full transition-colors ${
                    idx <= progressIndex ? 'bg-[#FF6B2B]' : 'bg-[var(--aegis-bg-elevated)]'
                  }`}
                />
              ))}
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {step === 'identifier' && (
              <div className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--aegis-text-secondary)]">
                    Username, Candidate ID, Email, or Mobile
                  </label>
                  <Input
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="e.g. m.kulkarni, CAND-2026-0042, trustee.one"
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') handleResolveIdentifier()
                    }}
                  />
                </div>

                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setDirectoryOpen(true)}
                    className="text-xs text-[#38BDF8] hover:underline cursor-pointer"
                  >
                    Browse 10-role Demo Account Directory →
                  </button>
                  <Button variant="primary" loading={loading} onClick={handleResolveIdentifier}>
                    Continue
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            )}

            {step === 'credential' && resolvedUser && (
              <div className="space-y-4">
                <div className="flex items-center justify-between rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2.5 text-xs">
                  <div>
                    <p className="font-semibold text-[var(--aegis-text-primary)]">
                      {resolvedUser.displayName}
                    </p>
                    <p className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
                      {resolvedUser.username} · Policy: {resolvedUser.authPolicy.requiredFactors.join(' + ')}
                    </p>
                  </div>
                  <Button size="xs" variant="ghost" onClick={() => setStep('identifier')}>
                    Change
                  </Button>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--aegis-text-secondary)]">
                    Password / Passphrase (demo: <code className="font-mono-tech">aegis-demo</code>)
                  </label>
                  <Input
                    type="password"
                    value={secret}
                    onChange={(e) => setSecret(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') handleValidateCredential()
                    }}
                  />
                </div>

                <div className="flex items-center justify-between">
                  {resolvedUser.authPolicy.allowRecoveryCode ? (
                    <button
                      type="button"
                      onClick={() => {
                        setError(null)
                        setStep('recovery')
                      }}
                      className="text-xs text-[var(--aegis-text-secondary)] hover:text-[var(--aegis-text-primary)] cursor-pointer"
                    >
                      Use recovery code
                    </button>
                  ) : (
                    <span className="text-[11px] text-[var(--aegis-text-muted)]">
                      Recovery codes disabled for candidate role
                    </span>
                  )}
                  <Button variant="primary" loading={loading} onClick={handleValidateCredential}>
                    <Lock className="h-3.5 w-3.5" />
                    Verify Credential
                  </Button>
                </div>
              </div>
            )}

            {step === 'factors' && resolvedUser && (
              <div className="space-y-4">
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

                {/* OTP factor */}
                {resolvedUser.authPolicy.requiredFactors.includes('otp') &&
                  !verifiedFactors.includes('otp') && (
                    <div className="space-y-3 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-[var(--aegis-text-primary)]">
                          Mock OTP Verification ({otpChallenge?.maskedDestination})
                        </span>
                        <span className="font-mono-tech text-[11px] text-[var(--aegis-text-secondary)]">
                          Expires in {otpSecondsLeft}s
                        </span>
                      </div>

                      {otpChallenge && (
                        <div className="rounded bg-[#FF6B2B]/10 px-2.5 py-1.5 font-mono-tech text-xs text-[#FF6B2B]">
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
                          disabled={!otpChallenge || otpChallenge.attemptsRemaining <= 0 || otpSecondsLeft <= 0}
                          onClick={handleVerifyOtp}
                        >
                          Verify OTP
                        </Button>
                      </div>

                      <div className="flex items-center justify-between text-[11px] text-[var(--aegis-text-muted)]">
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
                              className="text-[var(--aegis-text-muted)] hover:text-[#F59E0B] cursor-pointer"
                            >
                              Simulate Expiry
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={resendCooldown > 0}
                            onClick={handleIssueOtp}
                            className="inline-flex items-center gap-1 text-[#38BDF8] disabled:opacity-40 cursor-pointer"
                          >
                            <RefreshCw className="h-3 w-3" />
                            {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : 'Resend OTP'}
                          </button>
                        </div>
                      </div>
                    </div>
                  )}

                {/* Passkey / trusted device */}
                {resolvedUser.authPolicy.requiredFactors.includes('passkey_sim') &&
                  !verifiedFactors.includes('passkey_sim') && (
                    <div className="flex items-center justify-between rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3.5">
                      <div>
                        <p className="text-xs font-semibold text-[var(--aegis-text-primary)]">
                          Device-Bound Passkey Simulation
                        </p>
                        <p className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
                          Registered Device: {resolvedUser.registeredDeviceId}
                        </p>
                      </div>
                      <Button size="sm" variant="intel" onClick={() => markFactorVerified('passkey_sim')}>
                        <KeyRound className="h-3.5 w-3.5" />
                        Confirm Passkey
                      </Button>
                    </div>
                  )}

                {/* Biometric / Aadhaar factors */}
                {(resolvedUser.authPolicy.requiredFactors.includes('face_sim') &&
                  !verifiedFactors.includes('face_sim')) ||
                (resolvedUser.authPolicy.requiredFactors.includes('fingerprint_sim') &&
                  !verifiedFactors.includes('fingerprint_sim')) ||
                (resolvedUser.authPolicy.requiredFactors.includes('aadhaar_sim') &&
                  !verifiedFactors.includes('aadhaar_sim')) ? (
                  <GhostIdWorkspace
                    embedded
                    userId={resolvedUser.id}
                    syntheticAadhaarRef={resolvedUser.syntheticAadhaarRef}
                    defaultTab={
                      resolvedUser.authPolicy.requiredFactors.includes('aadhaar_sim') &&
                      !verifiedFactors.includes('aadhaar_sim')
                        ? 'aadhaar'
                        : resolvedUser.authPolicy.requiredFactors.includes('fingerprint_sim') &&
                            !verifiedFactors.includes('fingerprint_sim')
                          ? 'fingerprint'
                          : 'face'
                    }
                    onVerified={(method) => markFactorVerified(method)}
                  />
                ) : null}
              </div>
            )}

            {step === 'recovery' && resolvedUser && (
              <div className="space-y-3">
                <p className="text-xs text-[var(--aegis-text-secondary)]">
                  Enter a synthetic backup recovery code for{' '}
                  <strong className="text-[var(--aegis-text-primary)]">{resolvedUser.username}</strong>{' '}
                  (demo: <code className="font-mono-tech">AEGIS-REC-2026</code>).
                </p>
                <Input
                  value={recoveryCode}
                  onChange={(e) => setRecoveryCode(e.target.value)}
                  placeholder="AEGIS-REC-2026"
                  className="font-mono-tech"
                />
                <div className="flex justify-between">
                  <Button size="sm" variant="ghost" onClick={() => setStep('credential')}>
                    Back
                  </Button>
                  <Button size="sm" variant="primary" onClick={handleRecoveryLogin}>
                    Authenticate with Recovery Code
                  </Button>
                </div>
              </div>
            )}

            {error && (
              <div className="rounded-[6px] border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs text-[#F87171]">
                {error}
              </div>
            )}
          </CardContent>
          </Card>
        </section>
      </main>

      <footer className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-2 border-t border-[var(--aegis-border)] pt-3 text-[11px] text-[var(--aegis-text-muted)]">
        <span>Team Zero-Day · VerteX AEGIS Offline Demonstration Build</span>
        <span>Client-side authorization is demonstrative; backend enforcement required in production.</span>
      </footer>

      <Drawer
        open={directoryOpen}
        onClose={() => setDirectoryOpen(false)}
        title="Synthetic Demonstration Account Directory"
        subtitle="Select any account to prefill its identifier. All accounts use synthetic credential: aegis-demo"
      >
        <div className="space-y-2">
          {users.map((u) => {
            const def = ROLE_REGISTRY[u.role]
            return (
              <div
                key={u.id}
                className="flex items-center justify-between gap-3 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-xs font-semibold text-[var(--aegis-text-primary)]">
                      {u.displayName}
                    </span>
                    <Badge tone="accent">{def.shortLabel}</Badge>
                  </div>
                  <p className="mt-0.5 font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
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
    </div>
  )
}
