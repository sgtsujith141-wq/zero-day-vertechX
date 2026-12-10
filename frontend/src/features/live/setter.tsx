/** Paper Setter live workspace: own questions only, draft → submit, quota, finalisation into GhostForge. */
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, FilePlus2, Lock, Send } from 'lucide-react'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { LiveBadge, Mono, NoExam, QueryView, SectionTitle, Tag, useAction } from '@/features/live/kit'
import { useLiveExamId } from '@/services/live/hooks'
import { centralFetch } from '@/services/live/liveApi'

interface SetterItem {
  question_id: string
  topic_id: string
  stem: string
  options: string[]
  correct_option_index: number
  difficulty_b: number
  status: 'draft' | 'submitted'
  updated_at: string
}
interface Portfolio {
  exam_id: string
  setter_id: string
  exam_state: string
  quota_required: number
  submitted_count: number
  draft_count: number
  portfolio_finalized: boolean
  assigned_topics: Array<{ topic_id: string; topic_name: string }>
  items: SetterItem[]
}
interface Review {
  remaining_quota: number
  validation_warnings: string[]
  minimum_submissions: number
  ready_to_finalize: boolean
  portfolio_finalized: boolean
}

type Section = 'overview' | 'new' | 'questions' | 'review'

export function LiveSetter({ section }: { section: Section }) {
  const { examId } = useLiveExamId()
  return (
    <div className="space-y-5">
      <PageHeader title="Paper Setter" subtitle="Author questions for your assigned topic. You can see only your own questions." badge={<LiveBadge />} />
      {examId ? <SetterBody examId={examId} section={section} /> : <NoExam />}
    </div>
  )
}

function SetterBody({ examId, section }: { examId: string; section: Section }) {
  const port = useQuery({
    queryKey: ['live', 'setter-portfolio', examId],
    queryFn: () => centralFetch<Portfolio>(`/api/v1/exams/${examId}/setter/portfolio`),
  })
  const review = useQuery({
    queryKey: ['live', 'setter-review', examId],
    queryFn: () => centralFetch<Review>(`/api/v1/exams/${examId}/setter/review`),
  })
  const { run, busy } = useAction()
  const [editing, setEditing] = useState<SetterItem | null>(null)
  const [confirm, setConfirm] = useState(false)
  return (
    <QueryView query={port} title="portfolio">
      {(p) => {
        const locked = p.portfolio_finalized || p.exam_state !== 'DRAFT'
        const topic = p.assigned_topics[0]
        return (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <MetricTile label="Assigned topic" value={topic?.topic_id ?? '—'} meta={topic?.topic_name} />
              <MetricTile label="Submitted" value={`${p.submitted_count}/${p.quota_required}`} tone={p.submitted_count >= p.quota_required ? 'success' : 'default'} />
              <MetricTile label="Drafts" value={p.draft_count} />
              <MetricTile label="Portfolio" value={p.portfolio_finalized ? 'FINALISED' : 'OPEN'} tone={p.portfolio_finalized ? 'success' : 'default'} />
            </div>
            {locked && (
              <p className="text-xs text-[#A1A1AA]">
                {p.portfolio_finalized ? 'Your portfolio is finalised and locked.' : `Exam is ${p.exam_state}; authoring is closed.`}
              </p>
            )}
            {(section === 'new' || editing) && !locked && topic && (
              <QuestionEditor
                key={editing?.question_id ?? 'new'}
                examId={examId}
                topicId={topic.topic_id}
                initial={editing}
                onDone={() => setEditing(null)}
              />
            )}
            {(section === 'overview' || section === 'questions') && (
              <DataTable
                data={p.items}
                emptyMessage="You have not authored any questions yet."
                onRowClick={(r) => (!locked && r.status === 'draft' ? setEditing(r) : undefined)}
                columns={[
                  { accessorKey: 'question_id', header: 'ID', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                  { accessorKey: 'stem', header: 'Stem', cell: (c) => <span className="line-clamp-2">{String(c.getValue())}</span> },
                  { accessorKey: 'difficulty_b', header: 'Difficulty (setter estimate)' },
                  { accessorKey: 'status', header: 'Status', cell: (c) => <Tag ok={c.getValue() === 'submitted'}>{String(c.getValue())}</Tag> },
                  {
                    id: 'act',
                    header: '',
                    cell: (c) =>
                      c.row.original.status === 'draft' && !locked ? (
                        <Button size="xs" variant="secondary" disabled={busy !== null}
                          onClick={(e) => {
                            e.stopPropagation()
                            void run('Submit question', () => centralFetch<SetterItem>(`/api/v1/exams/${examId}/setter/questions/${c.row.original.question_id}:submit`, { method: 'POST' }), (x) => `${x.question_id} submitted`)
                          }}>
                          <Send className="h-3 w-3" /> Submit
                        </Button>
                      ) : null,
                  },
                ]}
              />
            )}
            {(section === 'review' || section === 'overview') && (
              <QueryView query={review} title="portfolio review">
                {(r) => (
                  <GlassPanel>
                    <SectionTitle>Finalise portfolio</SectionTitle>
                    <ul className="list-disc pl-5 text-xs text-[#E3E5E8]">
                      {r.validation_warnings.map((w) => <li key={w}>{w}</li>)}
                      <li>At least {r.minimum_submissions} submitted question(s) are required. Finalised questions go into the GhostForge bank for generation.</li>
                    </ul>
                    <Button className="mt-3" variant="primary" disabled={!r.ready_to_finalize || busy !== null} loading={busy === 'Finalise portfolio'} onClick={() => setConfirm(true)}>
                      {r.portfolio_finalized ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Lock className="h-3.5 w-3.5" />}
                      {r.portfolio_finalized ? 'Finalised' : 'Finalise portfolio'}
                    </Button>
                  </GlassPanel>
                )}
              </QueryView>
            )}
            <ConfirmationDialog
              open={confirm}
              onClose={() => setConfirm(false)}
              title="Finalise portfolio"
              description="Your submitted questions are locked and handed to GhostForge. This cannot be undone."
              confirmLabel="Finalise"
              onConfirm={async () => {
                setConfirm(false)
                await run('Finalise portfolio', () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/setter:finalize`, { method: 'POST', body: { confirm: true } }), () => 'portfolio locked')
              }}
            />
          </>
        )
      }}
    </QueryView>
  )
}

function QuestionEditor({ examId, topicId, initial, onDone }: { examId: string; topicId: string; initial: SetterItem | null; onDone: () => void }) {
  const { run, busy } = useAction()
  const [stem, setStem] = useState(initial?.stem ?? '')
  const [opts, setOpts] = useState<string[]>(initial?.options ?? ['', '', '', ''])
  const [correct, setCorrect] = useState(initial?.correct_option_index ?? 0)
  const [diff, setDiff] = useState(String(initial?.difficulty_b ?? 0))
  const body = { topic_id: topicId, stem, options: opts, correct_option_index: correct, difficulty_b: Number(diff) || 0 }
  const valid = stem.trim().length >= 15 && opts.every((o) => o.trim().length > 0)
  return (
    <GlassPanel>
      <SectionTitle>{initial ? `Edit draft ${initial.question_id}` : `New question — topic ${topicId}`}</SectionTitle>
      <textarea value={stem} onChange={(e) => setStem(e.target.value)} placeholder="Question stem (at least 15 characters)"
        className="h-24 w-full rounded-[10px] border border-white/30 bg-[#080809] p-2 text-sm" />
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        {opts.map((o, i) => (
          <label key={i} className="flex items-center gap-2 text-xs">
            <input type="radio" name="correct" checked={correct === i} onChange={() => setCorrect(i)} aria-label={`Option ${'ABCD'[i]} is correct`} />
            <span className="font-mono-tech">{'ABCD'[i]}</span>
            <Input value={o} onChange={(e) => setOpts((p) => p.map((x, j) => (j === i ? e.target.value : x)))} />
          </label>
        ))}
      </div>
      <label className="mt-2 block text-xs">
        Difficulty estimate (Rasch b, −3…3; setter estimate, uncalibrated)
        <Input value={diff} onChange={(e) => setDiff(e.target.value)} className="mt-1 max-w-[120px] font-mono-tech" />
      </label>
      <p className="mt-2 text-xs text-[#A1A1AA]">The correct answer is stored only at central and never shown on candidate screens.</p>
      <div className="mt-3 flex gap-2">
        <Button variant="primary" disabled={!valid || busy !== null} loading={busy === 'Save draft'}
          onClick={async () => {
            const r = initial
              ? await run('Save draft', () => centralFetch<SetterItem>(`/api/v1/exams/${examId}/setter/questions/${initial.question_id}`, { method: 'PUT', body }), (x) => `${x.question_id} saved`)
              : await run('Save draft', () => centralFetch<SetterItem>(`/api/v1/exams/${examId}/setter/questions`, { method: 'POST', body }), (x) => `${x.question_id} created as draft`)
            if (r) {
              if (!initial) {
                setStem('')
                setOpts(['', '', '', ''])
              }
              onDone()
            }
          }}>
          <FilePlus2 className="h-3.5 w-3.5" /> Save draft
        </Button>
        {initial && <Button variant="ghost" onClick={onDone}>Cancel</Button>}
      </div>
    </GlassPanel>
  )
}
