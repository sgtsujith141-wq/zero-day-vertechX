import { useMemo, useState } from 'react'
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Download, FileSearch, Play, Upload } from 'lucide-react'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input, Textarea } from '@/components/ui/Input'
import { Tabs } from '@/components/ui/Tabs'
import { SEED_QUESTIONS } from '@/mocks/fixtures/seedData'
import { downloadJson } from '@/lib/format'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'
import { toBackendLeakReport } from '@/types/mappers/contractMappers'

export function GhostTracePage() {
  const session = useAegisStore((s) => s.session)
  const reports = useAegisStore((s) => s.forensicReports)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [activeId, setActiveId] = useState(reports[0]?.investigationId ?? '')
  const [tab, setTab] = useState('graph')
  const [title, setTitle] = useState('Suspected Leak Batch — Custom Analysis')
  const [rawText, setRawText] = useState(() =>
    SEED_QUESTIONS.slice(0, 22)
      .map((q) => q.stem)
      .join('\n')
  )
  const [sourceDoc, setSourceDoc] = useState('synthetic-leak-22q.txt')
  const [isSimPdf, setIsSimPdf] = useState(false)
  const [edgeFilter, setEdgeFilter] = useState<'all' | 'established' | 'probabilistic'>('all')
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [running, setRunning] = useState(false)

  const activeReport = reports.find((r) => r.investigationId === activeId) ?? reports[0]

  const flowNodes = useMemo<Node[]>(() => {
    if (!activeReport) return []
    return activeReport.graph.nodes.map((n) => ({
      id: n.id,
      position: { x: n.x, y: n.y },
      data: {
        label: (
          <div className="text-left">
            <div className="text-[11px] font-semibold text-[#E8EDF3]">{n.label}</div>
            <div className="font-mono-tech text-[10px] text-[#94A3B8]">{n.subtitle}</div>
          </div>
        ),
      },
      style: {
        background: '#141D28',
        border: n.relationshipKind === 'probabilistic' ? '1px dashed #F59E0B' : '1px solid #2DD4BF',
        borderRadius: 6,
        padding: '8px 10px',
        width: 190,
      },
    }))
  }, [activeReport])

  const flowEdges = useMemo<Edge[]>(() => {
    if (!activeReport) return []
    return activeReport.graph.edges
      .filter((e) => edgeFilter === 'all' || e.relationshipKind === edgeFilter)
      .map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label,
        animated: e.relationshipKind === 'probabilistic',
        style: {
          stroke: e.relationshipKind === 'probabilistic' ? '#F59E0B' : '#2DD4BF',
          strokeDasharray: e.relationshipKind === 'probabilistic' ? '5 4' : undefined,
        },
        labelStyle: { fill: '#94A3B8', fontSize: 10 },
        labelBgStyle: { fill: '#080D14' },
      }))
  }, [activeReport, edgeFilter])

  const inspectedNode = activeReport?.graph.nodes.find((n) => n.id === selectedNodeId)

  async function handleRunInvestigation() {
    if (!session) return
    setRunning(true)
    try {
      const created = await getServices().forensic.submitLeakInvestigation(session, {
        title,
        sourceDocumentName: sourceDoc,
        rawText,
        isSimulatedExtraction: isSimPdf,
      })
      setActiveId(created.investigationId)
      pushToast({
        title: `Investigation ${created.investigationId} complete`,
        description: `${created.extractedCount} items analyzed`,
        tone: 'success',
      })
    } catch (err) {
      pushToast({
        title: 'Validation Error',
        description: err instanceof Error ? err.message : 'Check 20-90 item requirement.',
        tone: 'critical',
      })
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostTrace Forensic Intelligence"
        subtitle="Member 3 leak-attribution workspace: 20–90 item matching, Bayesian source hypotheses, and intelligence graph."
        badge={<SimulatedBadge label="Probabilistic Attribution" />}
        actions={
          activeReport ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                downloadJson(
                  `leak-report-${activeReport.investigationId}.v1.json`,
                  toBackendLeakReport(activeReport, 'EX-DEMO2026')
                )
              }
            >
              <Download className="h-3.5 w-3.5" />
              Export LeakReport (v1.0.0)
            </Button>
          ) : undefined
        }
      />

      <EnforcementNotice
        title="Evidentiary Standard"
        description="Probabilistic posterior hypotheses and credible intervals reflect statistical overlap only. They NEVER establish individual guilt. Solid borders denote established links; dashed amber borders denote probabilistic hypotheses."
      />

      {activeReport && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricTile label="Extracted Items" value={activeReport.extractedCount} target="20–90 items" tone="intel" icon={<FileSearch className="h-4 w-4" />} />
          <MetricTile
            label="Top Paper Posterior"
            value={
              activeReport.paperHypotheses[0]
                ? `${Math.round(activeReport.paperHypotheses[0].posteriorProbability * 100)}%`
                : 'N/A'
            }
            meta={activeReport.paperHypotheses[0]?.paperId}
            tone="warning"
          />
          <MetricTile
            label="Classification"
            value={activeReport.sourceClassification.replace(/_/g, ' ')}
            tone="accent"
          />
          <MetricTile
            label="Evidence Hash"
            value={activeReport.evidenceHash.slice(0, 18) + '...'}
            meta={activeReport.status}
            tone="default"
          />
        </div>
      )}

      <Tabs
        activeTab={tab}
        onChange={setTab}
        tabs={[
          { id: 'graph', label: 'Forensic Intelligence Graph' },
          { id: 'hypotheses', label: 'Hypotheses & Extracted Items' },
          { id: 'submit', label: 'New Leak Submission (20–90 Items)' },
        ]}
      />

      {tab === 'graph' && activeReport && (
        <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>{activeReport.title}</CardTitle>
                <CardDescription>Click any node to inspect established vs probabilistic evidence.</CardDescription>
              </div>
              <div className="flex gap-1.5">
                {(['all', 'established', 'probabilistic'] as const).map((f) => (
                  <Button
                    key={f}
                    size="xs"
                    variant={edgeFilter === f ? 'primary' : 'outline'}
                    onClick={() => setEdgeFilter(f)}
                  >
                    {f}
                  </Button>
                ))}
              </div>
            </CardHeader>
            <CardContent className="h-[420px] p-0">
              <ReactFlow
                nodes={flowNodes}
                edges={flowEdges}
                onNodeClick={(_, node) => setSelectedNodeId(node.id)}
                fitView
              >
                <Background color="#253241" gap={20} />
                <Controls />
                <MiniMap style={{ background: '#080D14' }} nodeColor="#2DD4BF" />
              </ReactFlow>
            </CardContent>
          </Card>

          <Card className="h-fit">
            <CardHeader>
              <CardTitle>Node & Evidence Inspector</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {inspectedNode ? (
                <>
                  <Badge tone={inspectedNode.relationshipKind === 'probabilistic' ? 'warning' : 'success'}>
                    {inspectedNode.relationshipKind}
                  </Badge>
                  <p className="text-sm font-semibold">{inspectedNode.label}</p>
                  <p className="font-mono-tech text-[11px] text-[var(--aegis-text-secondary)]">
                    {inspectedNode.subtitle}
                  </p>
                </>
              ) : (
                <p className="text-[var(--aegis-text-muted)]">Select a node in the graph to inspect details.</p>
              )}

              <div className="border-t border-[var(--aegis-border)] pt-3">
                <p className="mb-1.5 font-semibold text-[var(--aegis-text-primary)]">Evidence Limitations</p>
                <ul className="list-disc space-y-1 pl-4 text-[11px] text-[var(--aegis-text-secondary)]">
                  {activeReport.evidenceLimitations.map((lim, i) => (
                    <li key={i}>{lim}</li>
                  ))}
                </ul>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === 'hypotheses' && activeReport && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Ranked Candidate Paper Hypotheses</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {activeReport.paperHypotheses.map((h) => (
                <div
                  key={h.paperId}
                  className="flex items-center justify-between rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3"
                >
                  <div>
                    <p className="font-mono-tech font-semibold">
                      {h.paperId} · {h.centreIds.join(', ')}
                    </p>
                    <p className="text-[11px] text-[var(--aegis-text-secondary)]">
                      Matches: {h.matchedCount} · Unique evidence: {h.uniqueEvidenceCount}
                    </p>
                  </div>
                  <div className="text-right font-mono-tech">
                    <p className="font-semibold text-[#FBBF24]">
                      p = {h.posteriorProbability.toFixed(2)}
                    </p>
                    <p className="text-[10px] text-[var(--aegis-text-muted)]">
                      95% CI [{h.credibleInterval[0].toFixed(2)}, {h.credibleInterval[1].toFixed(2)}]
                    </p>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Extracted Leak Items ({activeReport.extractedCount})</CardTitle>
            </CardHeader>
            <CardContent className="max-h-80 space-y-1.5 overflow-y-auto text-xs">
              {activeReport.items.map((item) => (
                <div
                  key={item.itemIndex}
                  className="flex items-center justify-between gap-2 rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-1.5"
                >
                  <span className="truncate">
                    <strong className="font-mono-tech">#{item.itemIndex}</strong> {item.extractedText}
                  </span>
                  <Badge
                    tone={
                      item.matchType === 'exact'
                        ? 'success'
                        : item.matchType === 'edited'
                          ? 'intel'
                          : item.matchType === 'decoy'
                            ? 'warning'
                            : 'neutral'
                    }
                  >
                    {item.matchType}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === 'submit' && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Submit Suspected Leak Text or Synthetic PDF</CardTitle>
              <CardDescription>
                Requires 20–90 newline-separated items. Real arbitrary PDFs are not fabricated.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Investigation title" />
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setSourceDoc('synthetic-sample-leaked-paper.pdf')
                    setIsSimPdf(true)
                    setRawText(SEED_QUESTIONS.slice(0, 24).map((q) => q.stem).join('\n'))
                  }}
                >
                  <Upload className="h-3.5 w-3.5" />
                  Load Synthetic PDF Sample (24 items)
                </Button>
              </div>
            </div>

            <Textarea
              rows={8}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              className="font-mono-tech text-xs"
            />
            <div className="flex items-center justify-between">
              <span className="font-mono-tech text-xs text-[var(--aegis-text-secondary)]">
                Current item count: {rawText.split(/\r?\n/).filter((l) => l.trim()).length} (valid: 20–90)
              </span>
              <Button size="sm" variant="primary" loading={running} onClick={handleRunInvestigation}>
                <Play className="h-3.5 w-3.5" />
                Run GhostTrace Attribution
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
