import { Download, Scale } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { downloadJson } from '@/lib/format'
import { useAegisStore } from '@/stores/aegisStore'
import { toBackendFairnessReport } from '@/types/mappers/contractMappers'

export function FairnessAnalyticsPage() {
  const fairness = useAegisStore((s) => s.fairnessReport)
  const papers = useAegisStore((s) => s.papers)

  return (
    <div className="space-y-5">
      <PageHeader
        title="Fairness Analytics (Rasch Expected-Score Equivalence)"
        subtitle={`Report ${fairness.reportId} · Ability levels θ ∈ [${fairness.abilityLevels.join(', ')}]`}
        badge={<SimulatedBadge label="Demonstration Fairness Data" />}
        actions={
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              downloadJson(
                `fairness-report-${fairness.reportId}.v1.json`,
                toBackendFairnessReport(
                  fairness,
                  papers.slice(0, 3).map((p) => p.paperId)
                )
              )
            }
          >
            <Download className="h-3.5 w-3.5" />
            Export FairnessReport (v1.0.0)
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile
          label="Observed Max Spread"
          value={fairness.observedMaxSpread.toFixed(2)}
          target={`≤ ${fairness.maxPermittedSpread.toFixed(2)}`}
          tone={fairness.passed ? 'success' : 'critical'}
          icon={<Scale className="h-4 w-4" />}
        />
        <MetricTile
          label="Verification Status"
          value={fairness.passed ? 'PASSED' : 'FAILED'}
          meta={`${fairness.constraintViolations.length} violation(s)`}
          tone={fairness.passed ? 'success' : 'critical'}
        />
        <MetricTile
          label="Mean Pairwise Overlap"
          value={`${fairness.meanPairwiseOverlap} Qs`}
          meta={`Max overlap: ${fairness.maxPairwiseOverlap} Qs`}
          tone="intel"
        />
        <MetricTile
          label="Outlier Papers"
          value={fairness.outlierPaperIds.length}
          meta={fairness.outlierPaperIds.join(', ') || 'None'}
          tone={fairness.outlierPaperIds.length > 1 ? 'warning' : 'default'}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Rasch Test Characteristic Curves</CardTitle>
              <CardDescription>
                Expected score across 90-question papers at ability levels θ ∈ &#123;-1.0, 0.0, +1.0&#125;
              </CardDescription>
            </div>
            <Badge tone={fairness.passed ? 'success' : 'critical'}>
              Spread {fairness.observedMaxSpread.toFixed(2)} / {fairness.maxPermittedSpread.toFixed(2)}
            </Badge>
          </CardHeader>
          <CardContent className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={fairness.curves}>
                <CartesianGrid strokeDasharray="3 3" stroke="#242427" />
                <XAxis dataKey="theta" stroke="#94A3B8" fontSize={12} />
                <YAxis stroke="#94A3B8" fontSize={12} domain={[0, 90]} />
                <Tooltip contentStyle={{ backgroundColor: '#080809', borderColor: '#242427', fontSize: 12 }} />
                <Legend />
                <Line type="monotone" dataKey="minExpectedScore" name="Min Paper" stroke="#FFD60A" strokeWidth={2} isAnimationActive={false} />
                <Line type="monotone" dataKey="meanExpectedScore" name="Mean" stroke="#FFD60A" strokeWidth={2} isAnimationActive={false} />
                <Line type="monotone" dataKey="maxExpectedScore" name="Max Paper" stroke="#FFD60A" strokeWidth={2} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Expected-Score Spread vs. 0.50 Threshold</CardTitle>
              <CardDescription>
                Measured max − min spread at θ = -1, 0, +1 against maximum allowed 0.50 marks
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={fairness.curves}>
                <CartesianGrid strokeDasharray="3 3" stroke="#242427" />
                <XAxis dataKey="theta" stroke="#94A3B8" fontSize={12} />
                <YAxis stroke="#94A3B8" fontSize={12} domain={[0, 0.8]} />
                <Tooltip contentStyle={{ backgroundColor: '#080809', borderColor: '#242427', fontSize: 12 }} />
                <ReferenceLine y={fairness.maxPermittedSpread} stroke="#FFFFFF" strokeDasharray="4 4" label={{ value: 'Max 0.50', fill: '#FFFFFF', fontSize: 11 }} />
                <Bar dataKey="spread" name="Observed Spread" fill="#FFD60A" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {fairness.constraintViolations.length > 0 && (
        <Card className="border-[#FFFFFF]/40">
          <CardHeader>
            <CardTitle className="text-[#FFFFFF]">Constraint Violations Detected</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {fairness.constraintViolations.map((v, i) => (
              <div
                key={i}
                className="flex items-center justify-between rounded-[6px] border border-[#FFFFFF]/30 bg-[#FFFFFF]/10 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-mono-tech font-semibold text-[#FFFFFF]">{v.paperId}</span>
                  <span className="ml-2 text-[var(--aegis-text-primary)]">{v.detail}</span>
                </div>
                <Badge tone="critical">{v.rule}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
