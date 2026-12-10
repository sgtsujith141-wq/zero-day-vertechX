import { useMemo, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import type { ColumnDef } from '@tanstack/react-table'
import { AlertTriangle, CheckCircle2, Edit3, Plus, Send } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { DataTable } from '@/components/shared/DataTable'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input, Select, Textarea } from '@/components/ui/Input'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'
import type { QuestionItem, TopicId } from '@/types/generated/contracts'

const SETTER_QUOTA = 75

const questionSchema = z.object({
  topicId: z.string().min(1),
  stem: z.string().min(15, 'Question stem must be at least 15 characters.'),
  opt0: z.string().min(1, 'Option A required'),
  opt1: z.string().min(1, 'Option B required'),
  opt2: z.string().min(1, 'Option C required'),
  opt3: z.string().min(1, 'Option D required'),
  correctOptionIndex: z.coerce.number().min(0).max(3),
  difficultyB: z.coerce.number().min(-2.5).max(2.5),
})

type QuestionFormValues = z.infer<typeof questionSchema>

export function PaperSetterPage({
  section = 'overview',
}: {
  section?: 'overview' | 'new' | 'questions' | 'review'
}) {
  const session = useAegisStore((s) => s.session)
  const questions = useAegisStore((s) => s.questions)
  const topicRequirements = useAegisStore((s) => s.topicRequirements)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [submittingId, setSubmittingId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<'all' | 'draft' | 'submitted' | 'approved'>('all')
  const [finalizeOpen, setFinalizeOpen] = useState(false)
  const [portfolioFinalized, setPortfolioFinalized] = useState(false)

  const setterKey = session?.user.assignedSetterId ?? session?.user.id
  const ownQuestions = useMemo(
    () => questions.filter((q) => q.setterId === setterKey),
    [questions, setterKey]
  )
  const filteredQuestions = useMemo(() => {
    if (statusFilter === 'all') return ownQuestions
    return ownQuestions.filter((q) => q.status === statusFilter)
  }, [ownQuestions, statusFilter])

  const submittedCount = ownQuestions.filter((q) => q.status !== 'draft').length
  const remainingQuota = Math.max(0, SETTER_QUOTA - submittedCount)
  const duplicateStems = useMemo(() => {
    const seen = new Set<string>()
    const dupes: string[] = []
    for (const q of ownQuestions) {
      const norm = q.stem.trim().toLowerCase()
      if (seen.has(norm)) dupes.push(q.id)
      seen.add(norm)
    }
    return dupes
  }, [ownQuestions])

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<QuestionFormValues>({
    resolver: zodResolver(questionSchema) as never,
    defaultValues: {
      topicId: 'T01',
      correctOptionIndex: 0,
      difficultyB: 0,
    },
  })

  async function onSubmit(values: QuestionFormValues) {
    if (!session || portfolioFinalized) return
    if (editingId) {
      useAegisStore.setState((s) => ({
        questions: s.questions.map((q) =>
          q.id === editingId && q.status === 'draft'
            ? {
                ...q,
                topicId: values.topicId as TopicId,
                stem: values.stem,
                options: [values.opt0, values.opt1, values.opt2, values.opt3],
                correctOptionIndex: values.correctOptionIndex,
                difficultyB: values.difficultyB,
              }
            : q
        ),
      }))
      pushToast({ title: `Draft ${editingId} updated`, tone: 'success' })
      setEditingId(null)
    } else {
      const created = await getServices().generation.createQuestion(session, {
        topicId: values.topicId as TopicId,
        stem: values.stem,
        options: [values.opt0, values.opt1, values.opt2, values.opt3],
        correctOptionIndex: values.correctOptionIndex,
        difficultyB: values.difficultyB,
      })
      pushToast({ title: `Draft ${created.id} created`, tone: 'success' })
    }
    reset({
      topicId: values.topicId,
      correctOptionIndex: 0,
      difficultyB: 0,
      stem: '',
      opt0: '',
      opt1: '',
      opt2: '',
      opt3: '',
    })
  }

  async function handleSendForReview(questionId: string) {
    if (!session || portfolioFinalized) return
    setSubmittingId(questionId)
    try {
      await getServices().generation.submitQuestionForReview(session, questionId)
      pushToast({ title: `${questionId} submitted for review`, tone: 'info' })
    } finally {
      setSubmittingId(null)
    }
  }

  function loadDraftForEdit(q: QuestionItem) {
    if (q.status !== 'draft' || portfolioFinalized) return
    setEditingId(q.id)
    setValue('topicId', q.topicId)
    setValue('stem', q.stem)
    setValue('opt0', q.options[0] ?? '')
    setValue('opt1', q.options[1] ?? '')
    setValue('opt2', q.options[2] ?? '')
    setValue('opt3', q.options[3] ?? '')
    setValue('correctOptionIndex', q.correctOptionIndex)
    setValue('difficultyB', q.difficultyB)
  }

  const columns: ColumnDef<QuestionItem, unknown>[] = [
    { accessorKey: 'id', header: 'ID', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
    { accessorKey: 'topicId', header: 'Topic', cell: (c) => <Badge tone="intel" mono>{String(c.getValue())}</Badge> },
    {
      accessorKey: 'difficultyB',
      header: 'Rasch b',
      cell: (c) => <span className="font-mono-tech">{Number(c.getValue()).toFixed(2)}</span>,
    },
    {
      accessorKey: 'status',
      header: 'Status',
      cell: (c) => {
        const val = String(c.getValue())
        return <Badge tone={val === 'approved' ? 'success' : val === 'submitted' ? 'warning' : 'neutral'}>{val}</Badge>
      },
    },
    { accessorKey: 'stem', header: 'Stem', cell: (c) => <span className="line-clamp-1 max-w-sm">{String(c.getValue())}</span> },
    {
      id: 'actions',
      header: 'Action',
      cell: (c) => {
        const q = c.row.original
        return q.status === 'draft' && !portfolioFinalized ? (
          <div className="flex items-center gap-1.5">
            <Button size="xs" variant="outline" onClick={() => loadDraftForEdit(q)}>
              <Edit3 className="h-3 w-3" />
              Edit
            </Button>
            <Button
              size="xs"
              variant="primary"
              loading={submittingId === q.id}
              onClick={() => handleSendForReview(q.id)}
            >
              <Send className="h-3 w-3" />
              Submit
            </Button>
          </div>
        ) : (
          <span className="text-[11px] text-[#A1A1AA]">Locked</span>
        )
      },
    },
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title="Question Setter Authoring Workspace"
        subtitle={`Authoring as ${session?.user.displayName} · Setter ID ${setterKey} · Target Quota ${SETTER_QUOTA} items`}
      />

      <EnforcementNotice
        title="Setter Isolation Active (Pending Dedicated Setter API)"
        description="You can view and submit only your own synthetic questions. Other setters' items, final paper selections, and release tokens are hidden. Dedicated backend setter endpoints are documented for M1."
      />

      {section === 'overview' && (
        <div className="grid gap-4 sm:grid-cols-4">
          <GlassPanel className="!p-4">
            <p className="font-mono-tech text-[11px] uppercase text-[#A1A1AA]">Target Quota</p>
            <div className="mt-1">
              <DotMatrixNumber value={SETTER_QUOTA} size="md" tone="white" />
            </div>
            <p className="mt-1 text-[11px] text-[#A1A1AA]">40 setters × 75 = 3,000</p>
          </GlassPanel>
          <GlassPanel className="!p-4">
            <p className="font-mono-tech text-[11px] uppercase text-[#A1A1AA]">My Authored Items</p>
            <div className="mt-1">
              <DotMatrixNumber value={ownQuestions.length} size="md" tone="yellow" />
            </div>
          </GlassPanel>
          <GlassPanel className="!p-4">
            <p className="font-mono-tech text-[11px] uppercase text-[#A1A1AA]">Submitted / Approved</p>
            <div className="mt-1">
              <DotMatrixNumber value={submittedCount} size="md" tone="yellow" />
            </div>
          </GlassPanel>
          <GlassPanel className="!p-4">
            <p className="font-mono-tech text-[11px] uppercase text-[#A1A1AA]">Remaining Quota</p>
            <div className="mt-1">
              <DotMatrixNumber value={remainingQuota} size="md" tone="white" />
            </div>
            <p className="mt-1 text-[11px] text-[#A1A1AA]">Max ≤ 6 per paper</p>
          </GlassPanel>
        </div>
      )}

      {(section === 'overview' || section === 'new') && (
        <Card>
          <CardHeader>
            <CardTitle>
              {editingId ? `Edit Draft Question (${editingId})` : 'Create Synthetic Question'}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-xs text-[#E3E5E8]">Topic</label>
                  <Select {...register('topicId')}>
                    {topicRequirements.map((t) => (
                      <option key={t.topicId} value={t.topicId}>
                        {t.topicId} — {t.topicName}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-[#E3E5E8]">Correct Option (0-3)</label>
                  <Select {...register('correctOptionIndex')}>
                    <option value={0}>Option A</option>
                    <option value={1}>Option B</option>
                    <option value={2}>Option C</option>
                    <option value={3}>Option D</option>
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-[#E3E5E8]">Explicit Difficulty Estimate (Rasch b)</label>
                  <Input type="number" step="0.1" {...register('difficultyB')} />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs text-[#E3E5E8]">Question Stem (Synthetic Only)</label>
                <Textarea rows={2} {...register('stem')} placeholder="Enter synthetic technical question..." />
                {errors.stem && <p className="mt-1 text-xs text-[#FFFFFF]">{errors.stem.message}</p>}
              </div>

              <div className="grid gap-2 sm:grid-cols-2">
                <Input {...register('opt0')} placeholder="Option A" />
                <Input {...register('opt1')} placeholder="Option B" />
                <Input {...register('opt2')} placeholder="Option C" />
                <Input {...register('opt3')} placeholder="Option D" />
              </div>

              <div className="flex items-center gap-2">
                <Button type="submit" size="sm" variant="primary" disabled={portfolioFinalized} loading={isSubmitting}>
                  <Plus className="h-3.5 w-3.5" />
                  {editingId ? 'Save Draft Changes' : 'Save Draft Question'}
                </Button>
                {editingId && (
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      setEditingId(null)
                      reset()
                    }}
                  >
                    Cancel Edit
                  </Button>
                )}
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {(section === 'overview' || section === 'questions') && (
        <DataTable
          data={filteredQuestions}
          columns={columns}
          searchPlaceholder="Filter your authored questions..."
          toolbarExtra={
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
              className="h-8 w-36 text-xs"
            >
              <option value="all">All Statuses</option>
              <option value="draft">Draft</option>
              <option value="submitted">Submitted</option>
              <option value="approved">Approved</option>
            </Select>
          }
        />
      )}

      {(section === 'overview' || section === 'review') && (
        <GlassPanel className="space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-condensed text-base font-semibold uppercase tracking-[0.08em] text-white">
                Submission Review &amp; Portfolio Validation
              </h2>
              <p className="text-[#A1A1AA]">
                Verify topic coverage, missing options, and duplicate stems before final portfolio lock.
              </p>
            </div>
            <StatusTag tone={portfolioFinalized ? 'active' : 'outline'}>
              {portfolioFinalized ? 'PORTFOLIO LOCKED' : 'EDITABLE'}
            </StatusTag>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-[8px] border border-white/15 bg-[#080809] p-3">
              <p className="text-[#A1A1AA]">Quota Completion</p>
              <p className="mt-1 font-mono-tech text-sm font-semibold text-white">
                {submittedCount} / {SETTER_QUOTA} submitted ({remainingQuota} remaining)
              </p>
            </div>
            <div className="rounded-[8px] border border-white/15 bg-[#080809] p-3">
              <p className="text-[#A1A1AA]">Topics Covered</p>
              <p className="mt-1 font-mono-tech text-sm font-semibold text-white">
                {new Set(ownQuestions.map((q) => q.topicId)).size} / {topicRequirements.length} topics
              </p>
            </div>
            <div className="rounded-[8px] border border-white/15 bg-[#080809] p-3">
              <p className="text-[#A1A1AA]">Duplicate Stem Check</p>
              <p className="mt-1 flex items-center gap-1.5 font-mono-tech text-sm font-semibold text-[#FFD60A]">
                {duplicateStems.length === 0 ? (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5" /> 0 duplicates
                  </>
                ) : (
                  <>
                    <AlertTriangle className="h-3.5 w-3.5" /> {duplicateStems.length} duplicate(s)
                  </>
                )}
              </p>
            </div>
          </div>

          <div className="flex justify-end">
            <Button
              size="sm"
              variant="primary"
              disabled={portfolioFinalized}
              onClick={() => setFinalizeOpen(true)}
            >
              {portfolioFinalized ? 'Submission Finalized' : 'Finalize Setter Submission'}
            </Button>
          </div>
        </GlassPanel>
      )}

      <ConfirmationDialog
        open={finalizeOpen}
        onClose={() => setFinalizeOpen(false)}
        onConfirm={() => {
          setPortfolioFinalized(true)
          setFinalizeOpen(false)
          pushToast({
            title: 'Setter Portfolio Finalized',
            description: 'All draft editing controls are now locked.',
            tone: 'success',
          })
        }}
        title="Finalize Question Setter Portfolio"
        description="Locking your setter portfolio prevents subsequent draft edits outside authorized policy."
        confirmLabel="Finalize & Lock"
      />
    </div>
  )
}
