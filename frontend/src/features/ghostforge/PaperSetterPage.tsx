import { useMemo, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import type { ColumnDef } from '@tanstack/react-table'
import { Plus, Send } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { DataTable } from '@/components/shared/DataTable'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input, Select, Textarea } from '@/components/ui/Input'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'
import type { QuestionItem, TopicId } from '@/types/generated/contracts'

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

export function PaperSetterPage() {
  const session = useAegisStore((s) => s.session)
  const questions = useAegisStore((s) => s.questions)
  const topicRequirements = useAegisStore((s) => s.topicRequirements)
  const pushToast = useAegisStore((s) => s.pushToast)
  const [submittingId, setSubmittingId] = useState<string | null>(null)

  const setterKey = session?.user.assignedSetterId ?? session?.user.id
  const ownQuestions = useMemo(
    () => questions.filter((q) => q.setterId === setterKey),
    [questions, setterKey]
  )

  const {
    register,
    handleSubmit,
    reset,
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
    if (!session) return
    const created = await getServices().generation.createQuestion(session, {
      topicId: values.topicId as TopicId,
      stem: values.stem,
      options: [values.opt0, values.opt1, values.opt2, values.opt3],
      correctOptionIndex: values.correctOptionIndex,
      difficultyB: values.difficultyB,
    })
    pushToast({ title: `Draft ${created.id} created`, tone: 'success' })
    reset({ topicId: values.topicId, correctOptionIndex: 0, difficultyB: 0, stem: '', opt0: '', opt1: '', opt2: '', opt3: '' })
  }

  async function handleSendForReview(questionId: string) {
    if (!session) return
    setSubmittingId(questionId)
    try {
      await getServices().generation.submitQuestionForReview(session, questionId)
      pushToast({ title: `${questionId} submitted for review`, tone: 'info' })
    } finally {
      setSubmittingId(null)
    }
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
        return q.status === 'draft' ? (
          <Button
            size="xs"
            variant="primary"
            loading={submittingId === q.id}
            onClick={() => handleSendForReview(q.id)}
          >
            <Send className="h-3 w-3" />
            Submit
          </Button>
        ) : (
          <span className="text-[11px] text-[var(--aegis-text-muted)]">Locked</span>
        )
      },
    },
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title="Paper Setter Authoring Workspace"
        subtitle={`Authoring as ${session?.user.displayName} · Isolated to own synthetic items`}
      />

      <EnforcementNotice
        title="Setter Isolation Active"
        description="You can view and submit only your own synthetic questions. Other setters' items, final paper selections, and release tokens are hidden."
      />

      <div className="grid gap-3 sm:grid-cols-3">
        <MetricTile label="My Authored Items" value={ownQuestions.length} tone="accent" />
        <MetricTile
          label="Submitted / Approved"
          value={ownQuestions.filter((q) => q.status !== 'draft').length}
          tone="success"
        />
        <MetricTile label="Max Allowed / Paper" value="≤ 6" meta="Enforced by GhostForge" tone="intel" />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Create Synthetic Question</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-[var(--aegis-text-secondary)]">Topic</label>
                <Select {...register('topicId')}>
                  {topicRequirements.map((t) => (
                    <option key={t.topicId} value={t.topicId}>
                      {t.topicId} — {t.topicName}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-[var(--aegis-text-secondary)]">Correct Option (0-3)</label>
                <Select {...register('correctOptionIndex')}>
                  <option value={0}>Option A</option>
                  <option value={1}>Option B</option>
                  <option value={2}>Option C</option>
                  <option value={3}>Option D</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-[var(--aegis-text-secondary)]">Target Rasch b (-2.5 to +2.5)</label>
                <Input type="number" step="0.1" {...register('difficultyB')} />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs text-[var(--aegis-text-secondary)]">Question Stem (Synthetic Only)</label>
              <Textarea rows={2} {...register('stem')} placeholder="Enter synthetic technical question..." />
              {errors.stem && <p className="mt-1 text-xs text-[#FFFFFF]">{errors.stem.message}</p>}
            </div>

            <div className="grid gap-2 sm:grid-cols-2">
              <Input {...register('opt0')} placeholder="Option A" />
              <Input {...register('opt1')} placeholder="Option B" />
              <Input {...register('opt2')} placeholder="Option C" />
              <Input {...register('opt3')} placeholder="Option D" />
            </div>

            <Button type="submit" size="sm" variant="primary" loading={isSubmitting}>
              <Plus className="h-3.5 w-3.5" />
              Save Draft Question
            </Button>
          </form>
        </CardContent>
      </Card>

      <DataTable
        data={ownQuestions}
        columns={columns}
        searchPlaceholder="Filter your authored questions..."
      />
    </div>
  )
}
