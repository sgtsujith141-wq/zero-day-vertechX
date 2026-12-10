import { useState } from 'react'
import { CheckCircle2, IdCard, ShieldAlert } from 'lucide-react'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

export interface GhostIdWorkspaceProps {
  embedded?: boolean
  defaultTab?: 'aadhaar'
  userId?: string
  syntheticAadhaarRef?: string
  onVerified?: (method: 'aadhaar_sim') => void
}

/**
 * GhostID — Non-biometric Identity & Access verification workspace.
 * Face detection, face recognition, camera surveillance, and fingerprint
 * authorization have been intentionally removed from product scope.
 */
export function GhostIdWorkspace({
  embedded = false,
  userId,
  syntheticAadhaarRef,
  onVerified,
}: GhostIdWorkspaceProps) {
  const session = useAegisStore((s) => s.session)
  const effectiveUserId = userId ?? session?.user.id ?? 'usr-student-01'
  const effectiveAadhaar = syntheticAadhaarRef ?? session?.user.syntheticAadhaarRef ?? 'DEMO-AADHAAR-0042'

  const [aadhaarInput, setAadhaarInput] = useState(effectiveAadhaar)
  const [aadhaarOtp, setAadhaarOtp] = useState('')
  const [issuedDemoOtp, setIssuedDemoOtp] = useState<string | null>(null)
  const [aadhaarResult, setAadhaarResult] = useState<{ ok: boolean; note: string } | null>(null)
  const [aadhaarLoading, setAadhaarLoading] = useState(false)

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
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-3">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
              Identity &amp; Access Verification (GhostID)
            </h1>
            <p className="text-xs text-[var(--text-secondary)]">
              Non-biometric identity verification via synthetic reference and six-digit demonstration OTP.
            </p>
          </div>
          <SimulatedBadge label="Simulated Identity Provider" />
        </div>
      )}

      <EnforcementNotice
        title="Simulated Non-Biometric Identity Boundary"
        description="DEMO-AADHAAR-* references and 6-digit OTP challenges are simulated in memory without SMS transmission, biometric templates, camera capture, or UIDAI connectivity."
      />

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <IdCard className="h-4 w-4 text-[#FFD60A]" />
              <span>Synthetic Identity Reference &amp; OTP Verification</span>
            </CardTitle>
            <CardDescription>
              Uses unmistakably fictional identifiers (DEMO-AADHAAR-0042); no real Aadhaar numbers or biometric data permitted.
            </CardDescription>
          </div>
          <Badge tone={aadhaarResult?.ok ? 'success' : 'neutral'}>
            {aadhaarResult?.ok ? 'Verified (Simulated)' : 'Pending'}
          </Badge>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                Synthetic Aadhaar Reference
              </label>
              <Input
                value={aadhaarInput}
                onChange={(e) => setAadhaarInput(e.target.value)}
                placeholder="DEMO-AADHAAR-0042"
                className="font-mono-tech"
              />
            </div>
            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-[var(--text-secondary)]">
                Registered Contact 6-Digit Demo OTP
              </label>
              <div className="flex gap-2">
                <Input
                  value={aadhaarOtp}
                  onChange={(e) => setAadhaarOtp(e.target.value)}
                  placeholder="6-digit OTP"
                  className="font-mono-tech"
                  maxLength={6}
                />
                <Button size="sm" variant="secondary" onClick={issueAadhaarOtp}>
                  Send Demo OTP
                </Button>
              </div>
              {issuedDemoOtp && (
                <p className="font-mono-tech text-[11px] text-[#FFD60A]">
                  Dev-only Demo OTP issued: {issuedDemoOtp}
                </p>
              )}
            </div>
          </div>

          <Button size="sm" variant="primary" loading={aadhaarLoading} onClick={verifyAadhaar}>
            Confirm Identity Reference
          </Button>

          {aadhaarResult && (
            <div
              className={`flex items-start gap-2 rounded-[6px] border p-3 text-xs ${
                aadhaarResult.ok
                  ? 'border-[#FFD60A]/40 bg-[#FFD60A]/10 text-[#FFD60A]'
                  : 'border-[#FFFFFF]/40 bg-[#FFFFFF]/10 text-[#FFFFFF]'
              }`}
            >
              {aadhaarResult.ok ? (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
              ) : (
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              <span>{aadhaarResult.note}</span>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
