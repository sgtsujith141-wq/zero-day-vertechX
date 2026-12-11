/**
 * Investigator live workspace: GhostEvidence, GhostTrace, GhostBrain incidents, advisory recommendations,
 * human review. Attribution scores are UNCALIBRATED heuristic ranking scores and are never shown as
 * probabilities, percentages or intervals. Nothing here executes an operational action.
 */
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileSearch, FileUp, Fingerprint, Gavel, ShieldCheck } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { KV, LiveBadge, Mono, NoExam, QueryView, SectionTitle, Tag, short, useAction } from '@/features/live/kit'
import { POLL_MS, useLiveExamId } from '@/services/live/hooks'
import { centralFetch } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'

type Json = Record<string, unknown>

interface EvidenceItem {
  evidence_id: string
  sha256: string
  media_type: string
  size_bytes?: number
  kind: string
  original_name?: string | null
  incident_id?: string | null
  stored_at?: string
}

interface Incident {
  incident_id: string
  dedup_key: string
  summary?: string
  status?: string
  created_at?: string
  entry_counts?: Record<string, number>
}

function useEvidence(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'evidence', examId],
    queryFn: () => centralFetch<{ items: EvidenceItem[] }>(`/api/v1/exams/${examId}/evidence`),
    enabled: Boolean(examId),
    refetchInterval: POLL_MS * 2,
  })
}

function useIncidents(examId: string | null) {
  return useQuery({
    queryKey: ['live', 'incidents', examId],
    queryFn: () => centralFetch<{ incidents: Incident[] }>(`/api/v1/exams/${examId}/incidents`),
    enabled: Boolean(examId),
    refetchInterval: POLL_MS * 2,
  })
}

function Primitive({ obj, skip = [] }: { obj: Json; skip?: string[] }) {
  const rows = Object.entries(obj)
    .filter(([k, v]) => !skip.includes(k) && v !== null && v !== undefined && typeof v !== 'object')
    .map(([k, v]) => [k.replace(/_/g, ' '), <Mono key={k}>{String(v)}</Mono>] as [string, React.ReactNode])
  return <KV rows={rows} />
}

/** Heuristic score display: a bare 0–1 ranking value, explicitly not a probability. */
function Heuristic({ s }: { s: { value: number; method: string } | null | undefined }) {
  if (!s) return <span className="text-[#A1A1AA]">—</span>
  return (
    <span title={`Uncalibrated heuristic ranking score (${s.method}); NOT a probability`}>
      <Mono>{s.value.toFixed(3)}</Mono> <span className="text-[10px] text-[#A1A1AA]">heuristic · uncalibrated</span>
    </span>
  )
}

function Page({ title, subtitle, children }: { title: string; subtitle: string; children: (examId: string) => React.ReactNode }) {
  const { examId } = useLiveExamId()
  return (
    <div className="space-y-5">
      <PageHeader title={title} subtitle={subtitle} badge={<LiveBadge />} />
      {examId ? children(examId) : <NoExam />}
    </div>
  )
}

// ---------------------------------------------------------------- overview
export function LiveInvestigatorHome() {
  return (
    <Page title="Security Operations" subtitle="Incident-scoped forensic workspace">
      {(examId) => <InvestigatorOverview examId={examId} />}
    </Page>
  )
}

function InvestigatorOverview({ examId }: { examId: string }) {
  const ev = useEvidence(examId)
  const inc = useIncidents(examId)
  const rel = useQuery({
    queryKey: ['live', 'release-evidence', examId],
    queryFn: () => centralFetch<Json>(`/api/v1/exams/${examId}/forensics/release-evidence`),
    refetchInterval: POLL_MS * 2,
  })
  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <MetricTile label="Evidence items" value={ev.data?.items.length ?? '—'} />
        <MetricTile label="Incidents" value={inc.data?.incidents.length ?? '—'} />
        <MetricTile label="Exam" value={examId} />
        <MetricTile label="Automated actions" value="NONE" meta="GhostResponse is advisory only" />
      </div>
      <QueryView query={rel} title="release evidence">
        {(r) => (
          <GlassPanel>
            <SectionTitle>Release evidence snapshot</SectionTitle>
            <Primitive obj={r} />
          </GlassPanel>
        )}
      </QueryView>
    </>
  )
}

// ---------------------------------------------------------------- GhostEvidence
/** The verify endpoint reports `integrity_status` ("intact" when the stored bytes re-hash to the recorded SHA-256). */
export function evidenceIntact(r: Record<string, unknown>): boolean {
  return r.integrity_status === 'intact' || r.ok === true
}

export function LiveEvidenceVault() {
  return (
    <Page title="GhostEvidence" subtitle="Content-addressed, encrypted evidence with chain of custody">
      {(examId) => <EvidenceVault examId={examId} />}
    </Page>
  )
}

function EvidenceVault({ examId }: { examId: string }) {
  const ev = useEvidence(examId)
  const { run, busy } = useAction()
  const [sel, setSel] = useState<string | null>(null)
  const [detail, setDetail] = useState<Json | null>(null)
  const [custody, setCustody] = useState<Json[] | null>(null)
  return (
    <>
      <GlassPanel>
        <SectionTitle>Upload evidence</SectionTitle>
        <p className="text-xs text-[#A1A1AA]">The exact bytes are hashed and encrypted at rest. PDFs also get a derived text item.</p>
        <input
          type="file"
          className="mt-2 text-xs"
          disabled={busy !== null}
          onChange={async (e) => {
            const f = e.target.files?.[0]
            if (!f) return
            const bytes = new Uint8Array(await f.arrayBuffer())
            await run('Upload evidence', () =>
              centralFetch<{ evidence: EvidenceItem }>(`/api/v1/exams/${examId}/evidence`, {
                method: 'POST',
                rawBody: bytes,
                headers: { 'X-Original-Name': f.name.replace(/[^\w.-]/g, '_').slice(0, 100), 'X-Declared-Media-Type': f.type || 'application/octet-stream' },
                timeoutMs: 60_000,
              }), (r) => `${r.evidence.evidence_id} · sha256 ${short(r.evidence.sha256, 16)}`)
            e.target.value = ''
          }}
        />
      </GlassPanel>
      <QueryView query={ev} title="evidence">
        {(d) => (
          <DataTable
            data={d.items}
            onRowClick={(r) => {
              setSel(r.evidence_id)
              setDetail(null)
              setCustody(null)
            }}
            emptyMessage="No evidence stored for this exam yet."
            columns={[
              { accessorKey: 'evidence_id', header: 'Evidence', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
              { accessorKey: 'kind', header: 'Kind' },
              { accessorKey: 'media_type', header: 'Media type' },
              { accessorKey: 'sha256', header: 'SHA-256', cell: (c) => <Mono>{short(String(c.getValue()), 16)}</Mono> },
              { accessorKey: 'incident_id', header: 'Incident', cell: (c) => <Mono>{String(c.getValue() ?? '—')}</Mono> },
            ]}
          />
        )}
      </QueryView>
      {sel && (
        <GlassPanel>
          <SectionTitle>{sel}</SectionTitle>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" disabled={busy !== null} loading={busy === 'Verify evidence'}
              onClick={async () => setDetail((await run('Verify evidence', () => centralFetch<Json>(`/api/v1/exams/${examId}/evidence/${sel}:verify`, { method: 'POST' }), (r) => (evidenceIntact(r) ? 'intact: stored bytes match the recorded SHA-256' : `INTEGRITY FAILURE (${String(r.integrity_status ?? 'unknown')})`))) ?? null)}>
              <ShieldCheck className="h-3.5 w-3.5" /> Verify integrity
            </Button>
            <Button size="sm" variant="secondary" disabled={busy !== null}
              onClick={async () => {
                const r = await run('Load custody', () => centralFetch<{ custody: Json[] }>(`/api/v1/exams/${examId}/evidence/${sel}/custody`), (x) => `${x.custody.length} custody record(s)`)
                if (r) setCustody(r.custody)
              }}>
              <Fingerprint className="h-3.5 w-3.5" /> Chain of custody
            </Button>
          </div>
          {detail && <div className="mt-3"><Primitive obj={detail} /></div>}
          {custody && (
            <div className="mt-3">
              <DataTable
                data={custody}
                columns={Object.keys(custody[0] ?? {}).filter((k) => typeof custody[0]![k] !== 'object').slice(0, 6).map((k) => ({
                  accessorKey: k, header: k.replace(/_/g, ' '), cell: (c: { getValue: () => unknown }) => <Mono>{String(c.getValue() ?? '')}</Mono>,
                }))}
              />
            </div>
          )}
        </GlassPanel>
      )}
    </>
  )
}

// ---------------------------------------------------------------- GhostTrace + GhostBrain
interface ForensicPaper { paper_id: string; question_ids: string[]; status: string; centre_id: string | null }
interface BankQ { content: { question_id: string; stem: string } }

function stemOf(q: BankQ): string {
  return q.content.stem
}

export function LiveGhostTrace() {
  return (
    <Page title="GhostTrace" subtitle="Leak attribution over evidence-bound submissions (heuristic, uncalibrated)">
      {(examId) => <GhostTrace examId={examId} />}
    </Page>
  )
}

function GhostTrace({ examId }: { examId: string }) {
  const { run, busy } = useAction()
  const [items, setItems] = useState('')
  const [source, setSource] = useState('')
  const [leakId, setLeakId] = useState(() => `LEAK-${Date.now().toString(36).toUpperCase()}`)
  const [synthetic, setSynthetic] = useState<string | null>(null)
  const [result, setResult] = useState<Json | null>(null)
  const [analysis, setAnalysis] = useState<Json | null>(null)
  const lines = items.split('\n').map((s) => s.trim()).filter(Boolean)

  async function buildFromReleasedPaper() {
    const r = await run('Load released paper', async () => {
      const [papers, bank] = await Promise.all([
        centralFetch<{ papers: ForensicPaper[] }>(`/api/v1/exams/${examId}/forensics/papers`),
        centralFetch<{ questions: BankQ[] }>(`/api/v1/exams/${examId}/forensics/bank`),
      ])
      const released = papers.papers.filter((p) => p.status === 'released')
      if (!released.length) throw new Error('no paper has been released yet — forensic access to question content opens after release')
      const p = released[0]!
      const byId = new Map(bank.questions.map((q) => [q.content.question_id, stemOf(q)]))
      const stems = p.question_ids.slice(0, 30).map((id) => byId.get(id) ?? '').filter(Boolean)
      // light paraphrase of a few items, like a photographed / retyped leak
      const edited = stems.map((s, i) => (i % 7 === 3 ? s.replace(/\bthe\b/i, 'a') : s))
      return { paper: p, edited }
    }, (x) => `${x.edited.length} items from ${x.paper.paper_id}`)
    if (r) {
      setItems(r.edited.join('\n'))
      setSynthetic(r.paper.paper_id)
      setSource(`SYNTHETIC rehearsal leak built from released paper ${r.paper.paper_id} (centre ${r.paper.centre_id ?? '?'})`)
    }
  }

  async function investigate() {
    const submission = {
      schema_version: '1.2.0',
      leak_id: leakId,
      exam_id: examId,
      received_at: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
      source_description: source.slice(0, 1000),
      items: lines,
    }
    const bytes = new TextEncoder().encode(JSON.stringify(submission))
    setResult(null)
    setAnalysis(null)
    const out = await run('Leak investigation', async () => {
      // 1. evidence first: the exact bytes that later analysis is bound to
      const ev = await centralFetch<{ evidence: EvidenceItem }>(`/api/v1/exams/${examId}/evidence`, {
        method: 'POST', rawBody: bytes,
        headers: { 'X-Original-Name': `${leakId}.json`, 'X-Declared-Media-Type': 'application/json' },
      })
      // 2. GhostTrace attribution
      const trace = await centralFetch<Json>(`/api/v1/exams/${examId}/leaks`, { method: 'POST', body: submission, timeoutMs: 120_000 })
      // 3. GhostBrain incident bound to this leak, analysed from the stored evidence bytes
      let incident: Json
      try {
        incident = await centralFetch<Json>(`/api/v1/exams/${examId}/incidents`, {
          method: 'POST', body: { dedup_key: `leak:${leakId}`, summary: `Leak ${leakId}: ${lines.length} items` },
        })
      } catch (e) {
        throw new Error(`GhostTrace report produced; GhostBrain incident failed: ${(e as Error).message}`)
      }
      const incidentId = String(incident.incident_id)
      const corr = await centralFetch<Json>(`/api/v1/exams/${examId}/incidents/${incidentId}/correlate`, {
        method: 'POST', body: { evidence_id: ev.evidence.evidence_id }, timeoutMs: 120_000,
      })
      return { trace, corr: { ...corr, incident_id: incidentId } }
    }, (x) => `report ${String((x.trace.report as Json).report_id)} · incident ${String(x.corr.incident_id)}`)
    if (out) {
      setResult(out.trace)
      setAnalysis(out.corr)
      setLeakId(`LEAK-${Date.now().toString(36).toUpperCase()}`)
    }
  }

  const report = (result?.report ?? null) as Json | null
  return (
    <>
      <GlassPanel>
        <SectionTitle>Leak submission (20–90 items, one per line)</SectionTitle>
        <div className="grid gap-2 sm:grid-cols-[220px_1fr]">
          <Input value={leakId} onChange={(e) => setLeakId(e.target.value.replace(/[^\w:.-]/g, ''))} className="font-mono-tech" />
          <Input value={source} onChange={(e) => setSource(e.target.value)} placeholder="Source description (e.g. messaging channel, photo)" />
        </div>
        <textarea value={items} onChange={(e) => { setItems(e.target.value); setSynthetic(null) }}
          className="mt-2 h-48 w-full rounded-[10px] border border-white/30 bg-[#080809] p-2 text-xs"
          placeholder="Paste the leaked question texts here" />
        {synthetic && <p className="text-xs text-[#FFD60A]">Synthetic leak for the rehearsal, built from released paper {synthetic}. It is labelled as such in the submission.</p>}
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Button size="sm" variant="secondary" disabled={busy !== null} onClick={buildFromReleasedPaper}>
            <FileSearch className="h-3.5 w-3.5" /> Build rehearsal leak from a released paper
          </Button>
          <Button size="sm" variant="primary" disabled={busy !== null || lines.length < 20 || lines.length > 90} loading={busy === 'Leak investigation'} onClick={investigate}>
            <FileUp className="h-3.5 w-3.5" /> Store evidence & investigate ({lines.length} items)
          </Button>
        </div>
      </GlassPanel>
      {report && (
        <GlassPanel>
          <SectionTitle>GhostTrace report {String(report.report_id)}</SectionTitle>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <MetricTile label="Items" value={String(report.num_items)} />
            <MetricTile label="Source class" value={String(report.source_class)} />
            <MetricTile label="Estimated decoy fraction" value={Number(report.estimated_decoy_fraction).toFixed(2)} />
            <MetricTile label="Score kind" value={String(report.score_kind)} meta="ranking score, not a probability" />
          </div>
          <div className="mt-4">
            <DataTable
              data={(report.paper_attributions as Json[]) ?? []}
              columns={[
                { accessorKey: 'paper_id', header: 'Paper', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                { accessorKey: 'centre_ids', header: 'Centres', cell: (c) => <Mono>{((c.getValue() as string[]) ?? []).join(', ') || '—'}</Mono> },
                { accessorKey: 'matched_question_count', header: 'Matched questions' },
                { accessorKey: 'unique_evidence_count', header: 'Unique evidence' },
                { accessorKey: 'heuristic_score', header: 'Ranking score', cell: (c) => <Heuristic s={c.getValue() as { value: number; method: string }} /> },
              ]}
            />
          </div>
          <div className="mt-4">
            <KV rows={[
              ['Evidence (submission bytes)', <Mono key="e">{String(result?.submission_evidence_id)}</Mono>],
              ['Evidence SHA-256', <Mono key="s">{String(report.evidence_sha256)}</Mono>],
              ['Method', String(report.method)],
              ['Limitations', ((report.limitations as string[]) ?? []).join(' · ')],
              ['Interpretation', String(result?.interpretation ?? '')],
            ]} />
          </div>
        </GlassPanel>
      )}
      {analysis && <IncidentDetail examId={examId} incidentId={String(analysis.incident_id)} />}
    </>
  )
}

// ---------------------------------------------------------------- incidents / GhostBrain
export function LiveIncidents() {
  const [sel, setSel] = useState<string | null>(null)
  return (
    <Page title="Incidents" subtitle="GhostBrain incident records (append-only)">
      {(examId) => <IncidentList examId={examId} selected={sel} onSelect={setSel} />}
    </Page>
  )
}

function IncidentList({ examId, selected, onSelect }: { examId: string; selected: string | null; onSelect: (s: string) => void }) {
  const inc = useIncidents(examId)
  return (
    <>
      <QueryView query={inc} title="incidents">
        {(d) => (
          <DataTable
            data={d.incidents}
            onRowClick={(r) => onSelect(r.incident_id)}
            emptyMessage="No incidents recorded."
            columns={[
              { accessorKey: 'incident_id', header: 'Incident', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
              { accessorKey: 'dedup_key', header: 'Key', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
              { accessorKey: 'summary', header: 'Summary' },
              { accessorKey: 'status', header: 'Status', cell: (c) => <Tag>{String(c.getValue() ?? '—')}</Tag> },
              { accessorKey: 'created_at', header: 'Created', cell: (c) => <Mono>{String(c.getValue() ?? '')}</Mono> },
            ]}
          />
        )}
      </QueryView>
      {selected && <IncidentDetail examId={examId} incidentId={selected} />}
    </>
  )
}

export function LiveGhostResponse() {
  const [sel, setSel] = useState<string | null>(null)
  return (
    <Page title="GhostResponse" subtitle="Advisory recommendations and human review. Nothing is executed automatically.">
      {(examId) => <IncidentList examId={examId} selected={sel} onSelect={setSel} />}
    </Page>
  )
}

function IncidentDetail({ examId, incidentId }: { examId: string; incidentId: string }) {
  const role = useAegisStore((s) => s.session?.user.role)
  const isInvestigator = role === 'security_ops'
  const base = `/api/v1/exams/${examId}/incidents/${incidentId}`
  const hyp = useQuery({ queryKey: ['live', 'hyp', incidentId], queryFn: () => centralFetch<{ score_note: string; ranked_hypotheses: Json[] }>(`${base}/hypotheses`), enabled: isInvestigator })
  const asm = useQuery({ queryKey: ['live', 'asm', incidentId], queryFn: () => centralFetch<{ assessments: Json[] }>(`${base}/assessments`), enabled: isInvestigator })
  const tl = useQuery({ queryKey: ['live', 'tl', incidentId], queryFn: () => centralFetch<{ timeline: Json[] }>(`${base}/timeline`), enabled: isInvestigator })
  const rec = useQuery({ queryKey: ['live', 'rec', incidentId], queryFn: () => centralFetch<{ executed: boolean; recommendations: Json[] }>(`${base}/recommendations`) })
  const { run, busy } = useAction()
  const [comment, setComment] = useState('')
  return (
    <>
      {isInvestigator && (
        <QueryView query={hyp} title="hypotheses">
          {(h) => (
            <GlassPanel>
              <SectionTitle>Ranked hypotheses — {incidentId}</SectionTitle>
              <p className="mb-3 text-xs text-[#A1A1AA]">{h.score_note}. Hypotheses are not findings of guilt.</p>
              {h.ranked_hypotheses.length === 0 ? <p className="text-sm text-[#A1A1AA]">No analysis recorded yet.</p> : h.ranked_hypotheses.map((x, i) => (
                <div key={i} className="mb-3 border-b border-white/10 pb-3"><Primitive obj={x} /></div>
              ))}
            </GlassPanel>
          )}
        </QueryView>
      )}
      {isInvestigator && (
        <QueryView query={asm} title="risk assessments">
          {(a) => (
            <GlassPanel>
              <SectionTitle>Risk assessment</SectionTitle>
              {a.assessments.length === 0 ? <p className="text-sm text-[#A1A1AA]">None yet.</p> : <Primitive obj={a.assessments[a.assessments.length - 1]!} />}
            </GlassPanel>
          )}
        </QueryView>
      )}
      <QueryView query={rec} title="recommendations">
        {(r) => (
          <GlassPanel>
            <SectionTitle>Advisory recommendations (executed: {String(r.executed)})</SectionTitle>
            {r.recommendations.length === 0 ? <p className="text-sm text-[#A1A1AA]">None recorded.</p> : (
              <DataTable
                data={r.recommendations}
                columns={[
                  { accessorKey: 'priority', header: 'Priority' },
                  { accessorKey: 'action_type', header: 'Recommended action' },
                  { accessorKey: 'reason', header: 'Reason' },
                  { accessorKey: 'authorization_required', header: 'Authorization required' },
                  { accessorKey: 'execution_status', header: 'Execution', cell: (c) => <Tag>{String(c.getValue())}</Tag> },
                ]}
              />
            )}
            <div className="mt-4">
              <SectionTitle><Gavel className="mr-1 inline h-4 w-4" />Human review</SectionTitle>
              <Input value={comment} onChange={(e) => setComment(e.target.value.slice(0, 1000))} placeholder="Reviewer comment" />
              <div className="mt-2 flex flex-wrap gap-2">
                {(['accepted', 'rejected', 'needs_more_evidence'] as const).map((d) => (
                  <Button key={d} size="sm" variant={d === 'accepted' ? 'primary' : 'secondary'} disabled={busy !== null}
                    onClick={() => run('Record human review', () => centralFetch<{ sequence: number; created: boolean }>(`${base}/reviews`, {
                      method: 'POST', body: { decision: d, idempotency_key: `rev-${incidentId}-${Date.now()}`.slice(0, 64), comment },
                    }), (x) => `${d} recorded (entry ${x.sequence}); no action executed`)}>
                    {d.replace(/_/g, ' ')}
                  </Button>
                ))}
              </div>
              <p className="mt-2 text-xs text-[#A1A1AA]">A review is recorded in the incident log. Any operational step must be authorised and carried out separately by people.</p>
            </div>
          </GlassPanel>
        )}
      </QueryView>
      {isInvestigator && (
        <QueryView query={tl} title="timeline">
          {(t) => (
            <GlassPanel>
              <SectionTitle>Timeline</SectionTitle>
              {t.timeline.length === 0 ? <p className="text-sm text-[#A1A1AA]">No timeline entries.</p> : t.timeline.map((e, i) => (
                <div key={i} className="mb-2 border-b border-white/10 pb-2"><Primitive obj={(e.body as Json) ?? e} /></div>
              ))}
            </GlassPanel>
          )}
        </QueryView>
      )}
    </>
  )
}
