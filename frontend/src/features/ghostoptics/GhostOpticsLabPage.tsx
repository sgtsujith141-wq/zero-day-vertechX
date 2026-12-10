import { useState } from 'react'
import { Award, CheckCircle2, ShieldAlert, Upload, XCircle } from 'lucide-react'
import { GhostOpticsSurface, type GhostOpticsMode } from '@/components/security/GhostOpticsSurface'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input, Select } from '@/components/ui/Input'
import { browserCaptureProvider, FUTURE_SECURITY_ADAPTERS } from '@/security/capabilities/captureProtection'

const ALL_MODES: Array<{ id: GhostOpticsMode; label: string; note: string }> = [
  { id: 'standard', label: 'Standard', note: 'Maximum contrast & accessibility; no visual security overlay.' },
  { id: 'watermarked', label: 'Watermarked', note: 'Distributed GhostMark tokens + microtext perimeter strip.' },
  { id: 'spatial', label: 'Spatial Guilloché', note: 'Procedural SVG sine guilloché + grid + GhostMark.' },
  { id: 'privacy', label: 'Privacy Pattern', note: 'Guilloché + diagonal hatch + elevated watermark density.' },
]

export function GhostOpticsLabPage() {
  const [mode, setMode] = useState<GhostOpticsMode>('spatial')
  const [readabilityScore, setReadabilityScore] = useState('Unrecorded — enter observed rating')
  const [ocrResult, setOcrResult] = useState('Unrecorded — do not fabricate OCR metrics')
  const [watermarkRecovery, setWatermarkRecovery] = useState('Pending camera capture test')
  const [testConditions, setTestConditions] = useState('1440×900 · Browser Dev Mode · Standard Display')
  const [cameraPreviewUrl, setCameraPreviewUrl] = useState<string | null>(null)
  const capabilities = browserCaptureProvider.discoverCapabilities()

  const capabilityRows = [
    { label: 'Fullscreen API Supported', available: capabilities.fullscreenSupported },
    { label: 'Visibility / Blur Detection', available: capabilities.visibilityDetectionActive },
    { label: 'Clipboard Deterrent Listeners', available: capabilities.clipboardRestricted },
    { label: 'Local Webcam API', available: capabilities.webcamApiAvailable },
    { label: 'WebAuthn API Present', available: capabilities.webAuthnAvailable },
    { label: 'Native OS Capture Exclusion', available: capabilities.nativeEnforcementAvailable },
    { label: 'Hardware OS Attestation', available: capabilities.osAttestationAvailable },
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostOptics Protected Rendering Laboratory"
        subtitle="Compare procedural rendering modes, inspect browser vs native capabilities, and record empirical readability/OCR observations."
        badge={<SimulatedBadge label="Browser Deterrence Only" />}
      />

      <EnforcementNotice
        title="Honest Security Boundary"
        description="CSS/SVG patterns and browser event listeners are capture-deterrence and forensic-traceability layers ONLY. Static patterns do NOT prevent OS screenshots or external camera photography."
      />

      {/* Side-by-side 4-mode preview strip */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Rendering Mode Comparison Previews</CardTitle>
            <CardDescription>Click any mode card to inspect it at full size below.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {ALL_MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMode(m.id)}
              className={`text-left transition-all cursor-pointer rounded-[8px] ${
                mode === m.id ? 'ring-2 ring-[#2DD4BF]' : 'opacity-90 hover:opacity-100'
              }`}
            >
              <GhostOpticsSurface
                mode={m.id}
                examId="EX-DEMO2026"
                centreId="C001"
                paperId="P0002"
                sessionId="SES-LAB-001"
                pageOrQuestionRef="PREVIEW"
                className="h-full"
              >
                <div className="p-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[var(--aegis-text-primary)]">{m.label}</span>
                    {mode === m.id && <Badge tone="accent">Active</Badge>}
                  </div>
                  <p className="mt-1.5 text-[11px] leading-snug text-[var(--aegis-text-secondary)]">
                    {m.note}
                  </p>
                </div>
              </GhostOpticsSurface>
            </button>
          ))}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <Award className="h-4 w-4 text-[#2DD4BF]" />
                Active Specimen Preview ({mode})
              </CardTitle>
              <CardDescription>Synthetic sample question under selected GhostOptics mode</CardDescription>
            </div>
            <Select
              value={mode}
              onChange={(e) => setMode(e.target.value as GhostOpticsMode)}
              className="h-8 w-44 text-xs"
            >
              {ALL_MODES.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </Select>
          </CardHeader>
          <CardContent>
            <GhostOpticsSurface
              mode={mode}
              examId="EX-DEMO2026"
              centreId="C001"
              paperId="P0002"
              sessionId="SES-LAB-001"
              pageOrQuestionRef="Q-LAB-01"
              restrictSelection
            >
              <div className="p-5 text-sm leading-relaxed">
                <p className="font-semibold">Synthetic Sample Item (LAB-01)</p>
                <p className="mt-2">
                  In Shamir Secret Sharing with threshold t = 3 over GF(p), how many shares are
                  strictly required to reconstruct the constant term without ambiguity?
                </p>
                <ul className="mt-3 space-y-1 text-xs text-[var(--aegis-text-secondary)]">
                  <li>A. 1 share</li>
                  <li>B. 2 shares</li>
                  <li>C. 3 shares</li>
                  <li>D. All 5 shares</li>
                </ul>
              </div>
            </GhostOpticsSurface>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Empirical Measurement & Camera Test Log</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-[var(--aegis-text-secondary)]">
                  Human Readability Assessment
                </label>
                <Input value={readabilityScore} onChange={(e) => setReadabilityScore(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-[var(--aegis-text-secondary)]">
                  Test Conditions
                </label>
                <Input value={testConditions} onChange={(e) => setTestConditions(e.target.value)} />
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-[var(--aegis-text-secondary)]">
                  Observed OCR Measurement
                </label>
                <Input value={ocrResult} onChange={(e) => setOcrResult(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-[var(--aegis-text-secondary)]">
                  Watermark Recovery Result
                </label>
                <Input value={watermarkRecovery} onChange={(e) => setWatermarkRecovery(e.target.value)} />
              </div>
            </div>
            <div>
              <label className="mb-1 flex items-center gap-1.5 text-[var(--aegis-text-secondary)]">
                <Upload className="h-3.5 w-3.5" />
                Upload Camera Photo for Visual Comparison
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => {
                    const file = e.target.files?.[0]
                    if (file) setCameraPreviewUrl(URL.createObjectURL(file))
                  }}
                  className="block w-full text-xs text-[var(--aegis-text-secondary)]"
                />
                {cameraPreviewUrl && (
                  <Button size="xs" variant="ghost" onClick={() => setCameraPreviewUrl(null)}>
                    Clear
                  </Button>
                )}
              </div>
              {cameraPreviewUrl && (
                <img
                  src={cameraPreviewUrl}
                  alt="Uploaded test capture"
                  className="mt-2 max-h-36 rounded border border-[var(--aegis-border)] object-contain"
                />
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Browser vs Native Capability Matrix */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Browser Capability Discovery</CardTitle>
            <Badge tone="intel" mono>
              {capabilities.deploymentMode}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {capabilityRows.map((row) => (
              <div
                key={row.label}
                className="flex items-center justify-between rounded-[5px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2"
              >
                <span>{row.label}</span>
                <span
                  className={`inline-flex items-center gap-1 font-mono-tech ${
                    row.available ? 'text-[#4ADE80]' : 'text-[#94A3B8]'
                  }`}
                >
                  {row.available ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <XCircle className="h-3.5 w-3.5" />
                  )}
                  {row.available ? 'Available' : 'Unavailable'}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Future Native Security Adapters</CardTitle>
            <Badge tone="neutral">Requires Managed Host</Badge>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {FUTURE_SECURITY_ADAPTERS.map((ad) => (
              <div
                key={ad.id}
                className="flex items-center justify-between gap-3 rounded-[5px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2"
              >
                <div>
                  <p className="font-semibold">{ad.name}</p>
                  <p className="text-[11px] text-[var(--aegis-text-muted)]">{ad.reason}</p>
                </div>
                <Badge tone="neutral">Unavailable</Badge>
              </div>
            ))}
            <div className="flex items-start gap-2 pt-1 text-[11px] text-[var(--aegis-text-muted)]">
              <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Unavailable controls are reported explicitly rather than simulated as active enforcement.</span>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
