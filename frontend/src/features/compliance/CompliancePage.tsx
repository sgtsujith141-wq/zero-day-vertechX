import { CheckSquare, Download } from 'lucide-react'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { downloadJson } from '@/lib/format'
import { useAegisStore } from '@/stores/aegisStore'
import { toBackendComplianceResult } from '@/types/mappers/contractMappers'

export function CompliancePage() {
  const checks = useAegisStore((s) => s.complianceChecks)
  const examConfig = useAegisStore((s) => s.examConfig)

  const passed = checks.filter((c) => c.status === 'pass').length
  const failed = checks.filter((c) => c.status === 'fail').length
  const pending = checks.filter((c) => c.status === 'pending').length
  const na = checks.filter((c) => c.status === 'not_applicable').length

  return (
    <div className="space-y-5">
      <PageHeader
        title="Security & Governance Compliance Matrix (R01–R28)"
        subtitle="Honest evaluation matching docs/TESTING.md & tests/requirements_matrix.py. Pending requirements remain pending until backend tests pass."
        actions={
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              downloadJson(
                'aegis-compliance-result.v1.json',
                toBackendComplianceResult(checks, examConfig.examId)
              )
            }
          >
            <Download className="h-3.5 w-3.5" />
            Export ComplianceResult (v1.0.0)
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-4">
        <MetricTile label="Passed" value={passed} tone="success" icon={<CheckSquare className="h-4 w-4" />} />
        <MetricTile label="Failed" value={failed} tone={failed > 0 ? 'critical' : 'default'} />
        <MetricTile label="Pending Backend" value={pending} tone="warning" />
        <MetricTile label="Not Applicable" value={na} tone="default" />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Requirement Verification Register (R01–R28)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {checks.map((c) => (
            <div
              key={c.checkId}
              className="flex flex-wrap items-start justify-between gap-3 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 text-xs"
            >
              <div className="max-w-2xl space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono-tech font-semibold text-[#38BDF8]">{c.checkId}</span>
                  <Badge tone="neutral">{c.owner}</Badge>
                  <span className="font-semibold text-[var(--aegis-text-primary)]">{c.requirement}</span>
                </div>
                <p className="text-[11px] text-[var(--aegis-text-secondary)]">{c.evidenceSummary}</p>
              </div>
              <Badge
                tone={
                  c.status === 'pass'
                    ? 'success'
                    : c.status === 'fail'
                      ? 'critical'
                      : c.status === 'pending'
                        ? 'warning'
                        : 'neutral'
                }
              >
                {c.status.replace('_', ' ').toUpperCase()}
              </Badge>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  )
}
