/** Central Authority live workspace: overview, examinations & lifecycle, GhostForge, fairness. */
import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarPlus, Cpu, Layers, Lock, Send, ShieldCheck, Shuffle, Workflow } from 'lucide-react'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Modal } from '@/components/ui/Modal'
import {
  KV,
  LiveBadge,
  Mono,
  NoExam,
  QueryView,
  SectionTitle,
  Tag,
  short,
  useAction,
} from '@/features/live/kit'
import {
  POLL_MS,
  useDashboard,
  useExamSummary,
  usePaperAnalytics,
  useReadiness,
  useLiveExamId,
  type ExamSummary,
} from '@/services/live/hooks'
import { centralFetch, describeError } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'
import { checkExamDraft, defaultReleaseInput } from './examTime'

const STATES = ['DRAFT', 'GENERATED', 'SELECTED', 'FROZEN', 'DISTRIBUTED', 'RELEASE_READY', 'RELEASED', 'CLOSED']

function LifecycleRail({ state }: { state: string }) {
  const idx = STATES.indexOf(state)
  return (
    <div className="flex flex-wrap gap-1.5">
      {STATES.map((s, i) => (
        <Tag key={s} ok={i === idx} warn={i < idx}>
          {s}
        </Tag>
      ))}
    </div>
  )
}

export function LiveCommandCentre() {
  const { examId, loading } = useLiveExamId()
  const dash = useDashboard(examId)
  const ready = useReadiness(examId)
  if (!loading && !examId) {
    return (
      <div className="space-y-5">
        <PageHeader title="Command Centre" subtitle="Live examination overview" badge={<LiveBadge />} />
        <NoExam />
      </div>
    )
  }
  return (
    <div className="space-y-5">
      <PageHeader
        title="Command Centre"
        subtitle={`Live overview of ${examId ?? '…'} (refreshes every ${POLL_MS / 1000} s)`}
        badge={<LiveBadge />}
      />
      <QueryView query={dash} title="dashboard">
        {(d) => (
          <>
            <GlassPanel>
              <SectionTitle>Lifecycle</SectionTitle>
              <LifecycleRail state={d.exam.state} />
              <p className="mt-3 text-xs text-[#A1A1AA]">Data source: {d.data_source}</p>
            </GlassPanel>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <MetricTile label="Centres registered" value={d.centres.registered} meta={`${d.centres.offline_at_release} offline at release`} />
              <MetricTile label="Valid trustee approvals" value={`${d.approvals.valid.length}/${d.approvals.required}`} tone={d.approvals.valid.length >= 3 ? 'success' : 'default'} />
              <MetricTile label="Release tokens issued" value={d.releases.online + d.releases.offline} meta={`${d.releases.online} online · ${d.releases.offline} offline`} />
              <MetricTile label="Audit chains" value={d.audit.chains} meta={d.audit.central_chain_ok ? 'central chain verified' : 'central chain NOT verified'} tone={d.audit.central_chain_ok ? 'success' : 'critical'} />
            </div>
            <GlassPanel>
              <SectionTitle>Selection & assignments</SectionTitle>
              <KV
                rows={[
                  ['Selections', Object.entries(d.selection).map(([k, v]) => `${k}: ${v}`).join(' · ') || 'none yet'],
                  ['Assignments frozen', d.assignments.frozen ? 'yes' : 'no'],
                  ['Merkle root', <Mono key="r">{short(String(d.assignments.commitment?.merkle_root_sha256 ?? ''), 32)}</Mono>],
                  ['Blockchain', d.chain.configured ? `${d.chain.anchors.length} anchor(s)` : 'not configured on this backend'],
                  ['Incidents (central log)', d.incidents],
                ]}
              />
            </GlassPanel>
          </>
        )}
      </QueryView>
      <QueryView query={ready} title="release readiness">
        {(r) => (
          <GlassPanel>
            <SectionTitle>Release readiness gates</SectionTitle>
            <div className="flex flex-wrap gap-2">
              {Object.entries(r.gates).map(([k, v]) => (
                <Tag key={k} ok={v === true || v === 'reachable'}>
                  {k.replace(/_/g, ' ')}: {String(v)}
                </Tag>
              ))}
            </div>
            <p className="mt-3 text-xs text-[#A1A1AA]">
              Release at {r.release_at} · {r.note}
            </p>
          </GlassPanel>
        )}
      </QueryView>
    </div>
  )
}

export function LiveExaminations() {
  const { run, busy } = useAction()
  const exams = useQuery({
    queryKey: ['live', 'exams-all'],
    queryFn: () => centralFetch<{ exams: ExamSummary[] }>('/api/v1/exams', { auth: false }),
    refetchInterval: POLL_MS,
  })
  const [selected, setSelected] = useState<string | null>(null)
  const examId = selected ?? exams.data?.exams[0]?.exam_id ?? null
  const summary = useExamSummary(examId)
  const ready = useReadiness(examId)
  const [createOpen, setCreateOpen] = useState(false)
  const [newId, setNewId] = useState('')
  const [newRelease, setNewRelease] = useState(() => defaultReleaseInput())
  const [createError, setCreateError] = useState<string | null>(null)
  const qc = useQueryClient()
  const pushToast = useAegisStore((s) => s.pushToast)
  const draft = checkExamDraft(newId, newRelease)
  const [confirm, setConfirm] = useState<{ label: string; path: string; description: string } | null>(null)

  const steps: Array<{ label: string; path: string; when: string[]; icon: typeof Layers; description: string }> = [
    { label: 'Allocate candidate groups', path: 'allocation', when: ['GENERATED'], icon: Shuffle, description: 'Commit hidden A/B/C labels for every registered centre (POST /allocation).' },
    { label: 'Finalize selection', path: 'selection:finalize', when: ['GENERATED'], icon: Workflow, description: 'Close blind selection; centres without a signed choice get the pre-committed fallback (POST /selection:finalize).' },
    { label: 'Freeze assignments', path: 'assignments:freeze', when: ['SELECTED'], icon: Lock, description: 'Sign the Merkle root of all assignments; they become immutable (POST /assignments:freeze).' },
    { label: 'Anchor root on blockchain', path: 'chain:anchor', when: ['FROZEN', 'DISTRIBUTED', 'RELEASE_READY', 'RELEASED'], icon: ShieldCheck, description: 'Write the signed assignment root to the GhostLedger contract (POST /chain:anchor).' },
    { label: 'Distribute encrypted packages', path: 'distribute', when: ['FROZEN'], icon: Send, description: 'Seal per-centre bundles with the signed roster (POST /distribute). Centres then fetch them.' },
    { label: 'Close examination', path: 'close', when: ['RELEASED'], icon: Layers, description: 'Close the examination (POST /close).' },
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title="Examination Management"
        subtitle="Create examinations and execute server-authoritative lifecycle transitions."
        badge={<LiveBadge />}
        actions={
          <Button size="sm" variant="primary" onClick={() => { setNewRelease(defaultReleaseInput()); setCreateError(null); setCreateOpen(true) }}>
            <CalendarPlus className="h-3.5 w-3.5" />
            Create Examination
          </Button>
        }
      />
      <QueryView query={exams} title="examinations">
        {(d) =>
          d.exams.length === 0 ? (
            <NoExam />
          ) : (
            <DataTable
              data={d.exams}
              onRowClick={(row) => setSelected(row.exam_id)}
              columns={[
                { accessorKey: 'exam_id', header: 'Exam ID', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                { accessorKey: 'state', header: 'State', cell: (c) => <Tag ok>{String(c.getValue())}</Tag> },
                { accessorKey: 'release_at', header: 'Release (T)', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                { accessorKey: 'data_source', header: 'Papers' },
              ]}
            />
          )
        }
      </QueryView>
      {examId && (
        <QueryView query={summary} title="examination">
          {(ex) => (
            <GlassPanel>
              <SectionTitle>{ex.exam_id} lifecycle</SectionTitle>
              <LifecycleRail state={ex.state} />
              <div className="mt-4">
                <KV rows={[['Release time (T)', <Mono key="t">{ex.release_at}</Mono>], ['Time commitment', <Mono key="c">{short(ex.time_commitment, 40)}</Mono>]]} />
              </div>
              {ex.state === 'DRAFT' && (
                <p className="mt-4 text-xs text-[#A1A1AA]">Next: generate papers in GhostForge (after setters finalise their portfolios).</p>
              )}
              <div className="mt-4 flex flex-wrap gap-2">
                {steps
                  .filter((s) => s.when.includes(ex.state))
                  .map((s) => (
                    <Button
                      key={s.path}
                      size="sm"
                      variant="secondary"
                      loading={busy === s.label}
                      disabled={busy !== null}
                      onClick={() => setConfirm({ label: s.label, path: s.path, description: s.description })}
                    >
                      <s.icon className="h-3.5 w-3.5" />
                      {s.label}
                    </Button>
                  ))}
              </div>
              {ready.data && (
                <div className="mt-4 flex flex-wrap gap-2">
                  {Object.entries(ready.data.gates).map(([k, v]) => (
                    <Tag key={k} ok={v === true || v === 'reachable'}>
                      {k.replace(/_/g, ' ')}: {String(v)}
                    </Tag>
                  ))}
                </div>
              )}
            </GlassPanel>
          )}
        </QueryView>
      )}
      <ConfirmationDialog
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        title={confirm?.label ?? ''}
        description={confirm?.description ?? ''}
        confirmLabel="Execute on backend"
        onConfirm={async () => {
          const c = confirm
          setConfirm(null)
          if (!c || !examId) return
          await run(c.label, () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/${c.path}`, { method: 'POST', timeoutMs: 120_000 }),
            (r) => JSON.stringify(r).slice(0, 160))
        }}
      />
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create examination"
        subtitle="The release time is registered with the independent time service and cannot change afterwards."
        footer={
          <Button
            variant="primary"
            disabled={busy !== null || !draft.ok}
            onClick={async () => {
              if (!draft.ok || !draft.iso) return
              setCreateError(null)
              try {
                const r = await centralFetch<ExamSummary>('/api/v1/exams', { method: 'POST', body: { exam_id: draft.examId, release_at: draft.iso } })
                pushToast({ title: 'Create examination', description: `${r.exam_id} · ${r.state} · T=${r.release_at}`, tone: 'success' })
                setSelected(r.exam_id)
                setCreateOpen(false)
                await qc.invalidateQueries({ queryKey: ['live'] })
              } catch (err) {
                setCreateError(describeError(err)) // backend detail + code, verbatim
              }
            }}
          >
            Create on backend
          </Button>
        }
      >
        <div className="space-y-3">
          <label className="block text-xs text-[#E3E5E8]">
            Examination ID (EX-XXXX, 2–12 capitals/digits)
            <Input value={newId} onChange={(e) => setNewId(e.target.value)} placeholder="EX-DEMO01" className="mt-1 font-mono-tech" />
            {newId && draft.idError && <span className="mt-1 block text-[#FF8A80]" role="alert">{draft.idError}</span>}
          </label>
          <label className="block text-xs text-[#E3E5E8]">
            Release time T (your local time; stored as UTC)
            <Input type="datetime-local" value={newRelease} onChange={(e) => setNewRelease(e.target.value)} className="mt-1" />
            {draft.timeError && <span className="mt-1 block text-[#FF8A80]" role="alert">{draft.timeError}</span>}
          </label>
          {draft.iso && (
            <div className="rounded border border-white/10 p-2 text-xs text-[#E3E5E8]" data-testid="release-preview">
              <div>Local: <Mono>{draft.localLabel}</Mono></div>
              <div>UTC (sent): <Mono>{draft.utcLabel}</Mono>{draft.minutesAhead !== null && draft.minutesAhead >= 0 ? ` · in ${draft.minutesAhead} min` : ''}</div>
            </div>
          )}
          {createError && (
            <div className="rounded border border-[#FF8A80]/40 p-2 text-xs text-[#FF8A80]" role="alert" data-testid="create-error">
              Backend refused: {createError}
            </div>
          )}
        </div>
      </Modal>
    </div>
  )
}

export function LiveGhostForge() {
  const { examId } = useLiveExamId()
  const summary = useExamSummary(examId)
  const { run, busy } = useAction()
  const [seed, setSeed] = useState('2026')
  const [scale, setScale] = useState<'registered_centres' | 'full'>('registered_centres')
  const [result, setResult] = useState<Record<string, unknown> | null>(null)
  const [started, setStarted] = useState<number | null>(null)
  const [now, setNow] = useState(() => Date.now())
  if (!examId) {
    return (
      <div className="space-y-5">
        <PageHeader title="GhostForge" subtitle="Paper generation" badge={<LiveBadge />} />
        <NoExam />
      </div>
    )
  }
  const state = summary.data?.state
  const sources = result?.question_sources as Record<string, unknown> | undefined
  const scaleOut = result?.scale as Record<string, unknown> | undefined
  return (
    <div className="space-y-5">
      <PageHeader title="GhostForge" subtitle={`Generate candidate papers for ${examId} with M2 GhostForge (CP-SAT)`} badge={<LiveBadge />} />
      <GlassPanel>
        <SectionTitle>Generate papers</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="text-xs text-[#E3E5E8]">
            Seed
            <Input value={seed} onChange={(e) => setSeed(e.target.value.replace(/\D/g, ''))} className="mt-1 font-mono-tech" />
          </label>
          <label className="text-xs text-[#E3E5E8]">
            Scale
            <select
              value={scale}
              onChange={(e) => setScale(e.target.value as 'registered_centres' | 'full')}
              className="mt-1 h-11 w-full rounded-[10px] border border-white/30 bg-[#080809] px-3 text-sm text-white"
            >
              <option value="registered_centres">Registered centres (3 papers each) — demonstration</option>
              <option value="full">Official scale: 1,500 papers / 500 centres (~95 s)</option>
            </select>
          </label>
          <div className="flex items-end">
            <Button
              variant="primary"
              loading={busy === 'GhostForge generation'}
              disabled={busy !== null || state !== 'DRAFT'}
              onClick={async () => {
                setStarted(Date.now())
                const tick = window.setInterval(() => setNow(Date.now()), 500)
                const r = await run('GhostForge generation', () =>
                  centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/papers:generate`, {
                    method: 'POST',
                    body: { seed: Number(seed || 0), scale },
                    timeoutMs: 600_000,
                  }), (x) => `${String(x.papers ?? '')} papers ingested through the paper gate`)
                window.clearInterval(tick)
                setStarted(null)
                if (r) setResult(r)
              }}
            >
              <Cpu className="h-3.5 w-3.5" />
              Generate
            </Button>
          </div>
        </div>
        <p className="mt-3 text-xs text-[#A1A1AA]">
          Exam state: {state ?? '…'}{state && state !== 'DRAFT' ? ' — papers already generated; generation is closed.' : ''}
          {started !== null && ` · running ${Math.round((now - started) / 1000)} s (single request; do not resubmit)`}
        </p>
      </GlassPanel>
      {result && (
        <GlassPanel>
          <SectionTitle>Generation result (from the backend)</SectionTitle>
          <KV
            rows={[
              ['Source', String(result.source ?? '')],
              ['Scale', scaleOut ? `${String(scaleOut.mode)} · ${String(scaleOut.papers)} papers · ${String(scaleOut.centres)} centres${scaleOut.official_scale ? '' : ' (NOT the official 500-centre scale)'}` : '—'],
              ['Setter-authored questions used', String(sources?.setter_contributed ?? 0)],
              ['GhostForge template questions', String(sources?.ghostforge_template ?? '')],
              ['Contributing setters', ((sources?.contributing_setters as string[]) ?? []).join(', ') || 'none'],
              ['Setter difficulty', String(sources?.setter_difficulty ?? '')],
              ['Performance', JSON.stringify(result.performance ?? {})],
            ]}
          />
        </GlassPanel>
      )}
      <LiveFairnessPanel examId={examId} />
    </div>
  )
}

export function LiveFairnessPanel({ examId }: { examId: string }) {
  const a = usePaperAnalytics(examId)
  return (
    <QueryView query={a} title="paper analytics">
      {(d) => {
        const fr = (d.fairness_report ?? null) as Record<string, unknown> | null
        const spreads = (d.rasch_spreads ?? {}) as Record<string, Record<string, { spread?: number; min?: number; max?: number }>>
        const cand = spreads.candidates ?? {}
        const setterMax = ((d.exposure as Record<string, { setter?: { max_in_any_paper?: number } } | null> | undefined)?.candidates?.setter?.max_in_any_paper)
        const co = (d.centre_overlap ?? null) as { max_overlap: number; mean_overlap: number; pairs: number } | null
        if (!fr) {
          return (
            <GlassPanel>
              <SectionTitle>Fairness</SectionTitle>
              <p className="text-sm text-[#A1A1AA]">No papers generated yet for {examId}.</p>
            </GlassPanel>
          )
        }
        return (
          <GlassPanel>
            <SectionTitle>Fairness (measured by the backend)</SectionTitle>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {['-1.0', '0.0', '1.0'].map((t) => (
                <MetricTile
                  key={t}
                  label={`Expected-score spread θ=${t}`}
                  value={cand[t]?.spread !== undefined ? Number(cand[t]!.spread).toFixed(3) : '—'}
                  target="≤ 0.50"
                  tone={(cand[t]?.spread ?? 1) <= 0.5 ? 'success' : 'critical'}
                />
              ))}
              <MetricTile label="Fairness verdict" value={fr.passed ? 'PASS' : 'FAIL'} tone={fr.passed ? 'success' : 'critical'} />
            </div>
            <div className="mt-4">
              <KV
                rows={[
                  ['Report', <Mono key="r">{String(fr.report_id ?? '')}</Mono>],
                  ['Mean / max pairwise overlap', `${String(fr.mean_pairwise_overlap ?? '—')} / ${String(fr.max_pairwise_overlap ?? '—')}`],
                  ['Max question reuse', String(fr.max_question_reuse ?? '—')],
                  [
                    'Max questions from one setter in any paper',
                    <span key="s" data-testid="max-per-setter">
                      {String(setterMax ?? '—')} <Tag ok={setterMax !== undefined && setterMax <= 6}>{setterMax !== undefined && setterMax <= 6 ? 'within cap 6' : 'over cap 6'}</Tag>
                    </span>,
                  ],
                  [
                    'Intra-centre overlap (A/B/C held by one centre)',
                    <span key="o" data-testid="intra-centre-overlap">
                      {co ? `max ${String(co.max_overlap)} · mean ${String(co.mean_overlap)} shared questions over ${String(co.pairs)} pairs` : 'not allocated yet'}{' '}
                      {co && <Tag ok={co.max_overlap === 0}>{co.max_overlap === 0 ? 'zero overlap' : 'overlap'}</Tag>}
                    </span>,
                  ],
                  ['Generator', ((d.generator_versions as string[]) ?? []).join(', ')],
                  ['Data source', String(d.data_source ?? '')],
                ]}
              />
            </div>
          </GlassPanel>
        )
      }}
    </QueryView>
  )
}

export function LiveFairness() {
  const { examId } = useLiveExamId()
  return (
    <div className="space-y-5">
      <PageHeader title="Fairness Analytics" subtitle="Rasch expected-score spread across candidate papers" badge={<LiveBadge />} />
      {examId ? <LiveFairnessPanel examId={examId} /> : <NoExam />}
    </div>
  )
}
