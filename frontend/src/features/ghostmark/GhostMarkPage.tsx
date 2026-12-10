import { useState } from 'react'
import { CheckCircle2, Shield } from 'lucide-react'
import { GhostMarkOverlay } from '@/components/security/GhostMarkOverlay'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { getServices } from '@/services/factory'

export function GhostMarkPage() {
  const [centreId, setCentreId] = useState('C001')
  const [paperId, setPaperId] = useState('P0002')
  const [sessionId, setSessionId] = useState('SES-C001-001')
  const [tokenInput, setTokenInput] = useState('')

  const payload = getServices().watermark.generatePayload({
    examId: 'EX-DEMO2026',
    centreId,
    paperId,
    sessionId,
    terminalId: 'TERM-C001-01',
    pageOrQuestionRef: 'PAGE-01',
  })

  const verification = tokenInput ? getServices().watermark.verifyPayloadToken(tokenInput) : null

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostMark Forensic Watermarking"
        subtitle="Session-scoped, non-PII forensic watermark generation and token format verification."
        badge={<SimulatedBadge label="Unsigned Demo Tokens" />}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-[#2DD4BF]" />
              Watermark Payload Generator
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="grid grid-cols-3 gap-2">
              <Input value={centreId} onChange={(e) => setCentreId(e.target.value)} placeholder="Centre ID" />
              <Input value={paperId} onChange={(e) => setPaperId(e.target.value)} placeholder="Paper ID" />
              <Input value={sessionId} onChange={(e) => setSessionId(e.target.value)} placeholder="Session ID" />
            </div>
            <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 font-mono-tech">
              <p>Token: <strong className="text-[#2DD4BF]">{payload.token}</strong></p>
              <p className="mt-1 text-[11px] text-[var(--aegis-text-muted)]">
                Signature Status: {payload.signatureStatus}
              </p>
            </div>
            <div className="relative h-40 overflow-hidden rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-4">
              <GhostMarkOverlay
                examId={payload.examId}
                centreId={payload.centreId}
                paperId={payload.paperId}
                sessionId={payload.sessionId}
                pageOrQuestionRef={payload.pageOrQuestionRef}
                opacity={0.18}
              />
              <p className="relative z-10 text-xs text-[var(--aegis-text-secondary)]">
                Distributed watermark preview (no Aadhaar, names, or biometrics embedded).
              </p>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Watermark Token Verification</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex gap-2">
              <Input
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder="Paste WM-DEMO-XXXXXXXX"
                className="font-mono-tech"
              />
              <Button size="sm" variant="outline" onClick={() => setTokenInput(payload.token)}>
                Use Current
              </Button>
            </div>
            {verification && (
              <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 space-y-1.5">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className={`h-4 w-4 ${verification.validFormat ? 'text-[#22C55E]' : 'text-[#EF4444]'}`} />
                  <Badge tone={verification.validFormat ? 'success' : 'critical'}>
                    {verification.validFormat ? 'Valid Demo Format' : 'Invalid Format'}
                  </Badge>
                </div>
                <p className="text-[var(--aegis-text-secondary)]">{verification.decodedSummary}</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
