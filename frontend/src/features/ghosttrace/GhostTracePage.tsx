import { useMemo, useState } from 'react'
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { CheckCircle2, Download, FileSearch, KeyRound, Play, ShieldCheck, Upload } from 'lucide-react'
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
  const releaseState = useAegisStore((s) => s.releaseState)
  const forensicGrants = useAegisStore((s) => s.forensicGrants)
  const addForensicGrant = useAegisStore((s) => s.addForensicGrant)
  const evidenceRecords = useAegisStore((s) => s.evidenceRecords)
  const addEvidenceRecord = useAegisStore((s) => s.addEvidenceRecord)
  const verifyEvidenceRecord = useAegisStore((s) => s.verifyEvidenceRecord)
  const pushToast = useAegisStore((s) => s.pushToast)

  const hasPreReleaseAccess = releaseState.released || forensicGrants.length > 0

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
            <div className="text-[11px] font-semibold text-[#FFFFFF]">{n.label}</div>
            <div className="font-mono-tech text-[10px] text-[#94A3B8]">{n.subtitle}</div>
          </div>
        ),
      },
      style: {
        background: '#080809',
        border: n.relationshipKind === 'probabilistic' ? '1px dashed #FFD60A' : '1px solid #FFD60A',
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
          stroke: e.relationshipKind === 'probabilistic' ? '#FFD60A' : '#FFFFFF',
          strokeDasharray: e.relationshipKind === 'probabilistic' ? '5 4' : undefined,
        },
        labelStyle: { fill: '#A1A1AA', fontSize: 10 },
        labelBgStyle: { fill: '#000000' },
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
        title="Evidentiary Standard & M1/M3 Integration"
        description="Heuristic or posterior attribution hypotheses NEVER establish individual guilt. Supports M1/M3 GhostTrace & D047 contracts (scoreKind, adapterMode, evidenceBundleId) with no calibrated CI fabrication on uncalibrated scores."
      />

      {/* Pre-release Investigator Grant Banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] px-3.5 py-2.5 text-xs">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-[#FFD60A]" />
          <span>
            Pre-Release Forensic Access:{' '}
            <Badge tone={hasPreReleaseAccess ? 'success' : 'warning'}>
              {releaseState.released
                ? 'RELEASED'
                : forensicGrants.length > 0
                  ? `GRANTED (${forensicGrants[0].grantId})`
                  : '403 pre_release_restricted'}
            </Badge>
          </span>
        </div>
        {!hasPreReleaseAccess && (
          <Button
            size="xs"
            variant="outline"
            onClick={() => {
              addForensicGrant({
                grantId: `GRT-${String(forensicGrants.length + 1).padStart(3, '0')}`,
                examId: 'EX-DEMO2026',
                incidentId: 'INC-2026-0091',
                reason: 'Authorized pre-release leak triage (Demo Grant)',
                expiresAt: new Date(Date.now() + 60 * 60_000).toISOString(),
                scopes: ['forensics:bank', 'forensics:papers', 'forensics:assignments'],
              })
              pushToast({ title: 'X-Forensic-Grant activated (Demo)', tone: 'success' })
            }}
          >
            Simulate Early-Access Grant (X-Forensic-Grant)
          </Button>
        )}
      </div>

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
          { id: 'evidence', label: 'Evidence Vault & Custody', count: evidenceRecords.length },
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
                <Background color="#242427" gap={20} />
                <Controls />
                <MiniMap style={{ background: '#000000' }} nodeColor="#FFD60A" />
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
              {activeReport.paperHypotheses.map((h) => {
                const isCalibrated =
                  (h.scoreKind ?? activeReport.scoreKind) === 'calibrated_posterior' &&
                  h.calibrationStatus !== 'uncalibrated' &&
                  Array.isArray(h.credibleInterval)
                return (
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
                      <p className="font-semibold text-[#FFD60A]">
                        {isCalibrated ? 'posterior' : 'heuristic'} = {h.posteriorProbability.toFixed(2)}
                      </p>
                      <p className="text-[10px] text-[var(--aegis-text-muted)]">
                        {isCalibrated && h.credibleInterval
                          ? `95% CI [${h.credibleInterval[0].toFixed(2)}, ${h.credibleInterval[1].toFixed(2)}]`
                          : 'Uncalibrated ranking signal (not statistical proof)'}
                      </p>
                    </div>
                  </div>
                )
              })}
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

      {tab === 'evidence' && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>GhostEvidence Vault, Sandboxed PDF Intake &amp; Custody</CardTitle>
              <CardDescription>
                Mirrors M1 /evidence, /evidence/&#123;id&#125;/custody, and /evidence/&#123;id&#125;:verify APIs. Scanned PDFs return ocr_required without fabricating text.
              </CardDescription>
            </div>
            <Button
              size="xs"
              variant="primary"
              onClick={() => {
                const nextId = `EVD-${String(evidenceRecords.length + 1).padStart(4, '0')}`
                addEvidenceRecord({
                  evidenceId: nextId,
                  examId: 'EX-DEMO2026',
                  incidentId: 'INC-2026-0091',
                  originalName: `captured-leak-${nextId.toLowerCase()}.pdf`,
                  mediaType: 'application/pdf',
                  sha256: Array.from({ length: 64 }, (_, i) => ((i * 7 + evidenceRecords.length) % 16).toString(16)).join(''),
                  uploadedAt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
                  extractionStatus: 'ocr_required',
                  extractionReason: 'no_usable_text_layer',
                  flags: ['no_usable_text_layer', 'ocr_required'],
                  isDerived: false,
                  integrityVerified: false,
                  custodyEntries: [
                    {
                      timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
                      actor: session?.user.id ?? 'usr-forensic-01',
                      action: 'evidence_uploaded',
                    },
                  ],
                })
                pushToast({ title: `Evidence ${nextId} registered (ocr_required)`, tone: 'info' })
              }}
            >
              <Upload className="h-3.5 w-3.5" />
              Register Synthetic PDF Evidence
            </Button>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {evidenceRecords.map((ev) => (
              <div
                key={ev.evidenceId}
                className="flex flex-wrap items-center justify-between gap-3 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono-tech font-semibold">{ev.evidenceId}</span>
                    <span>{ev.originalName}</span>
                    <Badge tone={ev.extractionStatus === 'ok' ? 'success' : ev.extractionStatus === 'rejected' ? 'critical' : 'warning'} mono>
                      {ev.extractionStatus}
                    </Badge>
                    <Badge tone={ev.isDerived ? 'intel' : 'neutral'} mono>
                      {ev.isDerived ? 'derived' : 'original'}
                    </Badge>
                    <Badge tone={ev.integrityVerified ? 'success' : 'neutral'}>
                      {ev.integrityVerified ? 'SHA-256 Verified' : 'Unverified'}
                    </Badge>
                  </div>
                  <p className="font-mono-tech text-[10px] text-[var(--aegis-text-muted)]">
                    SHA-256: {ev.sha256} · Custody entries: {ev.custodyEntries.length}
                    {ev.flags.length > 0 ? ` · Flags: ${ev.flags.join(', ')}` : ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="xs"
                    variant="outline"
                    onClick={() => {
                      const purpose = window.prompt('Enter required retrieval purpose for audit log (GET /evidence/{id}/content?purpose=...):', 'forensic_chain_review')
                      if (!purpose || !purpose.trim()) {
                        pushToast({ title: 'Retrieval purpose is required by backend contract', tone: 'warning' })
                        return
                      }
                      pushToast({ title: `Retrieved ${ev.evidenceId} (purpose: ${purpose.trim()})`, tone: 'info' })
                    }}
                  >
                    Retrieve Content
                  </Button>
                  {!ev.integrityVerified ? (
                    <Button
                      size="xs"
                      variant="outline"
                      onClick={() => verifyEvidenceRecord(ev.evidenceId, session?.user.id ?? 'usr-forensic-01')}
                    >
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Verify (:verify)
                    </Button>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[#FFD60A]">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Verified
                    </span>
                  )}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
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
