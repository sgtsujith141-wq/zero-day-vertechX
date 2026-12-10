import { useEffect, useMemo, useRef, useState } from 'react'
import { Camera, CheckCircle2, Fingerprint, IdCard, RefreshCw, ShieldAlert, Sun } from 'lucide-react'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { Tabs } from '@/components/ui/Tabs'
import { WebAuthnHarness, type WebAuthnCapabilities } from '@/security/auth/webAuthnHarness'
import { LocalFacePresenceDetector, type FaceModelStatus } from '@/security/biometrics/facePresenceDetector'
import { GhostEyeDetector } from '@/security/vision/ghostEyeDetector'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

export interface GhostIdWorkspaceProps {
  embedded?: boolean
  defaultTab?: 'face' | 'fingerprint' | 'aadhaar'
  userId?: string
  syntheticAadhaarRef?: string
  onVerified?: (method: 'face_sim' | 'fingerprint_sim' | 'aadhaar_sim') => void
}

export function GhostIdWorkspace({
  embedded = false,
  defaultTab = 'face',
  userId,
  syntheticAadhaarRef,
  onVerified,
}: GhostIdWorkspaceProps) {
  const session = useAegisStore((s) => s.session)
  const effectiveUserId = userId ?? session?.user.id ?? 'usr-student-01'
  const effectiveAadhaar = syntheticAadhaarRef ?? session?.user.syntheticAadhaarRef ?? 'DEMO-AADHAAR-0042'

  const [tab, setTab] = useState<string>(defaultTab)

  // Face & ML runtime detectors
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const faceDetector = useMemo(() => new LocalFacePresenceDetector({ requiredConsecutiveFrames: 2 }), [])
  const eyeDetector = useMemo(() => new GhostEyeDetector({ requiredConsecutiveFrames: 3 }), [])
  const webAuthnHarness = useMemo(() => new WebAuthnHarness(), [])

  const [cameraStatus, setCameraStatus] = useState<'idle' | 'ready' | 'unavailable' | 'denied'>('idle')
  const [faceModelStatus, setFaceModelStatus] = useState<FaceModelStatus>('uninitialized')
  const [lightingQuality, setLightingQuality] = useState<'Optimal' | 'Low' | 'Unchecked'>('Unchecked')
  const [faceResult, setFaceResult] = useState<{ ok: boolean; note: string } | null>(null)
  const [faceLoading, setFaceLoading] = useState(false)
  const [webAuthnCaps, setWebAuthnCaps] = useState<WebAuthnCapabilities | null>(null)

  // Fingerprint state
  const [fpProgress, setFpProgress] = useState(0)
  const [fpResult, setFpResult] = useState<{ ok: boolean; note: string } | null>(null)
  const [fpLoading, setFpLoading] = useState(false)
  const webAuthnAvailable = typeof window !== 'undefined' && Boolean(window.PublicKeyCredential)

  // Aadhaar sim state
  const [aadhaarInput, setAadhaarInput] = useState(effectiveAadhaar)
  const [aadhaarOtp, setAadhaarOtp] = useState('')
  const [issuedDemoOtp, setIssuedDemoOtp] = useState<string | null>(null)
  const [aadhaarResult, setAadhaarResult] = useState<{ ok: boolean; note: string } | null>(null)
  const [aadhaarLoading, setAadhaarLoading] = useState(false)

  useEffect(() => {
    void webAuthnHarness.discoverCapabilities().then(setWebAuthnCaps)
    return () => {
      if (streamRef.current) {
        for (const track of streamRef.current.getTracks()) track.stop()
      }
      faceDetector.dispose()
      eyeDetector.dispose()
    }
  }, [faceDetector, eyeDetector, webAuthnHarness])

  async function requestCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraStatus('unavailable')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
      }
      setCameraStatus('ready')
      setLightingQuality('Optimal')
      setFaceModelStatus('loading')
      const initRes = await faceDetector.initializeModel()
      setFaceModelStatus(initRes.status)
    } catch {
      setCameraStatus('denied')
      setLightingQuality('Unchecked')
    }
  }

  async function runFaceVerification(simulateFailure = false) {
    setFaceLoading(true)
    try {
      const res = await getServices().biometric.verifySimulatedFace(effectiveUserId, simulateFailure)
      setFaceResult({ ok: res.ok, note: res.note })
      if (res.ok) onVerified?.('face_sim')
    } finally {
      setFaceLoading(false)
    }
  }

  async function runFingerprintVerification(simulateFailure = false) {
    setFpLoading(true)
    setFpProgress(25)
    await new Promise((r) => setTimeout(r, 180))
    setFpProgress(70)
    try {
      const res = await getServices().biometric.verifySimulatedFingerprint(effectiveUserId, simulateFailure)
      setFpProgress(100)
      setFpResult({ ok: res.ok, note: res.sensorNote })
      if (res.ok) onVerified?.('fingerprint_sim')
    } finally {
      setFpLoading(false)
    }
  }

  async function issueAadhaarOtp() {
    const ch = await getServices().otp.issueOtp(aadhaarInput)
    setIssuedDemoOtp(ch.demoCode)
    setAadhaarOtp(ch.demoCode)
    setAadhaarResult(null)
  }

  async function verifyAadhaar() {
    setAadhaarLoading(true)
    try {
      const res = await getServices().biometric.verifySimulatedAadhaar(
        effectiveUserId,
        aadhaarInput,
        aadhaarOtp
      )
      setAadhaarResult({ ok: res.ok, note: `${res.maskedRef} — ${res.note}` })
      if (res.ok) onVerified?.('aadhaar_sim')
    } catch (err) {
      setAadhaarResult({ ok: false, note: err instanceof Error ? err.message : 'Verification failed.' })
    } finally {
      setAadhaarLoading(false)
    }
  }

  return (
    <div className="space-y-4">
      {!embedded && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--aegis-border)] pb-3">
          <div>
            <h1 className="font-display text-xl font-semibold text-[var(--aegis-text-primary)]">
              GhostID Biometric & Identity Verification
            </h1>
            <p className="text-xs text-[var(--aegis-text-secondary)]">
              Local presence checks and explicitly simulated identity adapters. No frames or templates are stored.
            </p>
          </div>
          <SimulatedBadge label="Simulated Biometric Providers" />
        </div>
      )}

      <EnforcementNotice
        title="Biometric & Identity Boundary"
        description="Local webcam preview checks camera availability only. Identity matching, liveness, fingerprint verification, and DEMO-AADHAAR-* checks are simulated and do not connect to UIDAI or external biometric services."
      />

      <Tabs
        activeTab={tab}
        onChange={setTab}
        tabs={[
          { id: 'face', label: 'Face Verification' },
          { id: 'fingerprint', label: 'Fingerprint Authorization' },
          { id: 'aadhaar', label: 'Simulated Aadhaar Ref' },
        ]}
      />

      {tab === 'face' && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <Camera className="h-4 w-4 text-[#FF6B2B]" />
                <span>Face Presence & Simulated Identity Match</span>
              </CardTitle>
              <CardDescription>
                Distinguishes local camera availability from simulated identity verification.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Badge tone={faceModelStatus === 'ready' ? 'success' : faceModelStatus === 'unavailable' ? 'warning' : 'neutral'}>
                BlazeFace: {faceModelStatus}
              </Badge>
              <Badge tone={cameraStatus === 'ready' ? 'success' : 'neutral'}>
                Camera: {cameraStatus.toUpperCase()}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-[1.25fr_1fr]">
            <div className="relative flex min-h-[240px] aspect-video items-center justify-center overflow-hidden rounded-[6px] border border-[var(--aegis-border)] bg-[#080D14]">
              {cameraStatus === 'ready' ? (
                <video ref={videoRef} autoPlay playsInline muted className="h-full w-full object-cover" />
              ) : (
                <div className="px-4 text-center text-xs text-[var(--aegis-text-secondary)]">
                  <Camera className="mx-auto mb-2 h-7 w-7 text-[var(--aegis-text-muted)]" />
                  <p>Local webcam preview inactive.</p>
                  <p className="mt-1 text-[11px] text-[var(--aegis-text-muted)]">
                    Frames stay strictly in browser memory.
                  </p>
                </div>
              )}
              {/* Face positioning guide */}
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 flex items-center justify-center"
              >
                <div className="h-36 w-28 rounded-full border border-dashed border-[#FF6B2B]/60" />
              </div>
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2 text-xs">
                <span className="flex items-center gap-1.5 text-[var(--aegis-text-secondary)]">
                  <Sun className="h-3.5 w-3.5 text-[#F59E0B]" />
                  Lighting Quality
                </span>
                <span className="font-mono-tech font-medium text-[var(--aegis-text-primary)]">
                  {lightingQuality}
                </span>
              </div>

              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={requestCamera}>
                  Enable Local Camera Preview
                </Button>
                <Button
                  size="sm"
                  variant="primary"
                  loading={faceLoading}
                  onClick={() => runFaceVerification(false)}
                >
                  Run Simulated Match
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  loading={faceLoading}
                  onClick={() => runFaceVerification(true)}
                >
                  Simulate Match Failure
                </Button>
              </div>

              {faceResult && (
                <div
                  className={`rounded-[6px] border px-3 py-2.5 text-xs ${
                    faceResult.ok
                      ? 'border-[#22C55E]/40 bg-[#22C55E]/10 text-[#4ADE80]'
                      : 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#F87171]'
                  }`}
                >
                  <div className="flex items-center gap-2 font-semibold">
                    {faceResult.ok ? (
                      <CheckCircle2 className="h-4 w-4" />
                    ) : (
                      <ShieldAlert className="h-4 w-4" />
                    )}
                    <span>{faceResult.ok ? 'Verification Passed (Simulated)' : 'Verification Failed'}</span>
                  </div>
                  <p className="mt-1 text-[11px] opacity-90">{faceResult.note}</p>
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {tab === 'fingerprint' && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <Fingerprint className="h-4 w-4 text-[#38BDF8]" />
                <span>Fingerprint Authorization (Deterministic Mock + WebAuthn Probe)</span>
              </CardTitle>
              <CardDescription>
                Browsers cannot read raw fingerprint minutiae or distinguish specific biometric hardware via WebAuthn.
              </CardDescription>
            </div>
            <Badge tone={webAuthnAvailable ? 'intel' : 'neutral'}>
              WebAuthn API: {webAuthnAvailable ? 'Supported' : 'Unavailable'}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center gap-4 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-4">
              <div className="flex h-14 w-14 items-center justify-center rounded-[8px] border border-[#38BDF8]/30 bg-[#38BDF8]/10 text-[#38BDF8]">
                <Fingerprint className="h-7 w-7" />
              </div>
              <div className="flex-1 space-y-1.5">
                <p className="text-xs font-medium text-[var(--aegis-text-primary)]">
                  Touch-Sensor Instructions (Simulated)
                </p>
                <p className="text-[11px] text-[var(--aegis-text-secondary)]">
                  {webAuthnCaps?.note ??
                    'Trigger the deterministic mock sensor below to test authorization success or failure states.'}
                </p>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--aegis-bg-panel)]">
                  <div
                    className="h-full bg-[#38BDF8] transition-all duration-200"
                    style={{ width: `${fpProgress}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="primary"
                loading={fpLoading}
                onClick={() => runFingerprintVerification(false)}
              >
                Simulate Sensor Match
              </Button>
              <Button
                size="sm"
                variant="danger"
                loading={fpLoading}
                onClick={() => runFingerprintVerification(true)}
              >
                Simulate Sensor Mismatch
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setFpProgress(0)
                  setFpResult(null)
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Reset
              </Button>
            </div>

            {fpResult && (
              <div
                className={`rounded-[6px] border px-3 py-2 text-xs ${
                  fpResult.ok
                    ? 'border-[#22C55E]/40 bg-[#22C55E]/10 text-[#4ADE80]'
                    : 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#F87171]'
                }`}
              >
                {fpResult.note}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {tab === 'aadhaar' && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <IdCard className="h-4 w-4 text-[#FF6B2B]" />
                <span>Simulated Identity Reference Verification</span>
              </CardTitle>
              <CardDescription>
                Accepts synthetic references only (e.g. DEMO-AADHAAR-0042). Never enter real Aadhaar numbers.
              </CardDescription>
            </div>
            <SimulatedBadge label="No UIDAI Connection" />
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--aegis-text-secondary)]">
                  Synthetic Identity Reference
                </label>
                <Input
                  value={aadhaarInput}
                  onChange={(e) => setAadhaarInput(e.target.value)}
                  placeholder="DEMO-AADHAAR-0042"
                  className="font-mono-tech"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--aegis-text-secondary)]">
                  Demonstration OTP (6 digits)
                </label>
                <div className="flex gap-2">
                  <Input
                    value={aadhaarOtp}
                    onChange={(e) => setAadhaarOtp(e.target.value)}
                    placeholder="6-digit OTP"
                    className="font-mono-tech"
                  />
                  <Button size="sm" variant="outline" onClick={issueAadhaarOtp}>
                    Send Demo OTP
                  </Button>
                </div>
                {issuedDemoOtp && (
                  <p className="mt-1 font-mono-tech text-[11px] text-[#FF6B2B]">
                    Dev-only OTP: {issuedDemoOtp}
                  </p>
                )}
              </div>
            </div>

            <Button size="sm" variant="primary" loading={aadhaarLoading} onClick={verifyAadhaar}>
              Confirm Synthetic Identity
            </Button>

            {aadhaarResult && (
              <div
                className={`rounded-[6px] border px-3 py-2 text-xs ${
                  aadhaarResult.ok
                    ? 'border-[#22C55E]/40 bg-[#22C55E]/10 text-[#4ADE80]'
                    : 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#F87171]'
                }`}
              >
                {aadhaarResult.note}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
