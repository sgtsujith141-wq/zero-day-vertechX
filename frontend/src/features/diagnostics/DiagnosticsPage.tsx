import { useState } from 'react'
import { Activity, Cpu, KeyRound, Server } from 'lucide-react'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { browserCaptureProvider, FUTURE_SECURITY_ADAPTERS } from '@/security/capabilities/captureProtection'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

export function DiagnosticsPage() {
  const runtime = getRuntimeConfig()
  const caps = browserCaptureProvider.discoverCapabilities()
  const operatorToken = useAegisStore((s) => s.operatorToken)
  const setOperatorToken = useAegisStore((s) => s.setOperatorToken)
  const [tokenDraft, setTokenDraft] = useState('')
  const [pingResult, setPingResult] = useState<string | null>(null)
  const [pingLoading, setPingLoading] = useState(false)

  async function runLivePingDiagnostic() {
    setPingLoading(true)
    try {
      const res = await fetch(`${runtime.apiBaseUrl}/health`, { method: 'GET' })
      setPingResult(`Backend responded HTTP ${res.status}`)
    } catch (err) {
      setPingResult(
        `Backend unreachable at ${runtime.apiBaseUrl} (${err instanceof Error ? err.message : 'Network error'}). Expected in offline mock mode.`
      )
    } finally {
      setPingLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="System Health & Integration Diagnostics"
        subtitle="Adapter status, browser capability discovery, and deployment mode boundaries."
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <MetricTile label="Data Adapter Mode" value={runtime.dataMode.toUpperCase()} tone="accent" icon={<Server className="h-4 w-4" />} />
        <MetricTile label="Deployment Mode" value={caps.deploymentMode} tone="intel" icon={<Cpu className="h-4 w-4" />} />
        <MetricTile label="Native OS Enforcement" value="UNAVAILABLE" meta="Browser sandbox" tone="warning" icon={<Activity className="h-4 w-4" />} />
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Integration Diagnostic Probe</CardTitle>
            <CardDescription>
              No HTTP requests are made in mock mode unless you explicitly trigger this probe.
            </CardDescription>
          </div>
          <Button size="sm" variant="outline" loading={pingLoading} onClick={runLivePingDiagnostic}>
            Probe {runtime.apiBaseUrl}/health
          </Button>
        </CardHeader>
        {pingResult && (
          <CardContent className="text-xs font-mono-tech text-[var(--aegis-text-secondary)]">
            {pingResult}
          </CardContent>
        )}
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-[#FF6B2B]" />
              Authorized Local Operator Token (X-Operator-Token)
            </CardTitle>
            <CardDescription>
              Required for /local/v1/* centre LAN endpoints. Stored in memory only; never embedded in frontend assets.
            </CardDescription>
          </div>
          <Badge tone={operatorToken ? 'success' : 'neutral'}>
            {operatorToken ? 'TOKEN LOADED (MEMORY)' : 'NOT SET'}
          </Badge>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-2">
          <Input
            type="password"
            value={tokenDraft}
            onChange={(e) => setTokenDraft(e.target.value)}
            placeholder="Paste operator token from <data-dir>/operator_token"
            className="max-w-sm font-mono-tech text-xs"
          />
          <Button
            size="sm"
            variant="primary"
            disabled={!tokenDraft.trim()}
            onClick={() => {
              setOperatorToken(tokenDraft.trim())
              setTokenDraft('')
            }}
          >
            Authorize Session
          </Button>
          {operatorToken && (
            <Button size="sm" variant="ghost" onClick={() => setOperatorToken(null)}>
              Clear Token
            </Button>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>M1 / M3 Forensic Endpoint Readiness</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs">
          <div className="flex items-center justify-between rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2">
            <span><code className="font-mono-tech">/api/v1/exams/&#123;exam&#125;/evidence</code> &amp; <code className="font-mono-tech">release-evidence</code></span>
            <Badge tone="success">M1 READY (8a6fe41)</Badge>
          </div>
          <div className="flex items-center justify-between rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2">
            <span><code className="font-mono-tech">POST /api/v1/exams/&#123;exam&#125;/leaks</code> (GhostTrace)</span>
            <Badge tone="warning">501 PENDING M3</Badge>
          </div>
          <div className="flex items-center justify-between rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2">
            <span><code className="font-mono-tech">/api/v1/exams/&#123;exam&#125;/incidents</code> (GhostBrain)</span>
            <Badge tone="warning">501 PENDING M3</Badge>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Deployment Modes &amp; Native Security Adapters</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs">
          <div className="flex items-center justify-between rounded border border-[#22C55E]/30 bg-[#22C55E]/10 px-3 py-2">
            <span><strong>Development Browser Mode</strong> (Active)</span>
            <Badge tone="success">ACTIVE</Badge>
          </div>
          {FUTURE_SECURITY_ADAPTERS.map((a) => (
            <div
              key={a.id}
              className="flex items-center justify-between rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2"
            >
              <div>
                <p className="font-semibold">{a.name}</p>
                <p className="text-[11px] text-[var(--aegis-text-muted)]">{a.reason}</p>
              </div>
              <Badge tone="neutral">UNAVAILABLE</Badge>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  )
}
