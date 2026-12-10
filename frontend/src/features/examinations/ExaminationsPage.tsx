import { useState } from 'react'
import { CalendarPlus, CheckCircle2, Layers, Lock, ShieldCheck } from 'lucide-react'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { ContextInspector } from '@/components/shared/ContextInspector'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Modal } from '@/components/ui/Modal'
import { formatNumber, formatTimestamp } from '@/lib/format'
import { getRuntimeConfig } from '@/services/config'
import { httpExamLifecycle } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'
import type { ExamConfig, ExamLifecycleState } from '@/types/generated/contracts'

const LIFECYCLE_ORDER: ExamLifecycleState[] = [
  'DRAFT',
  'GENERATED',
  'ALLOCATED',
  'SELECTED',
  'FROZEN',
  'DISTRIBUTED',
  'RELEASED',
  'CLOSED',
]

export function ExaminationsPage() {
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const pushToast = useAegisStore((s) => s.pushToast)
  const appendAuditEvent = useAegisStore((s) => s.appendAuditEvent)
  const runtime = getRuntimeConfig()
  const isLive = runtime.dataMode === 'live'

  const [exams, setExams] = useState<ExamConfig[]>(() => [
    { ...examConfig, lifecycleState: examConfig.lifecycleState ?? 'DISTRIBUTED' },
  ])
  const [selectedExamId, setSelectedExamId] = useState(examConfig.examId)
  const [createOpen, setCreateOpen] = useState(false)
  const [confirmAction, setConfirmAction] = useState<{
    title: string
    description: string
    nextState: ExamLifecycleState
    endpointLabel: string
  } | null>(null)
  const [busy, setBusy] = useState(false)

  const [newId, setNewId] = useState('EX-WINTER2026')
  const [newTitle, setNewTitle] = useState('Joint Technical Security Assessment 2026')
  const [newReleaseAt, setNewReleaseAt] = useState(() =>
    new Date(Date.now() + 3600_000).toISOString().slice(0, 16)
  )
  const [newDuration, setNewDuration] = useState('180')
  const [newCentres, setNewCentres] = useState('500')

  const activeExam = exams.find((e) => e.examId === selectedExamId) ?? exams[0]!

  async function handleCreateExam() {
    const cleanId = newId.trim().toUpperCase()
    if (!cleanId || !newTitle.trim()) {
      pushToast({ title: 'Examination ID and name required', tone: 'warning' })
      return
    }
    if (exams.some((e) => e.examId === cleanId)) {
      pushToast({ title: `Examination ${cleanId} already exists`, tone: 'warning' })
      return
    }
    const isoRelease = new Date(newReleaseAt).toISOString().replace(/\.\d+Z$/, 'Z')
    setBusy(true)
    try {
      if (isLive && session) {
        await httpExamLifecycle.createExam(
          { exam_id: cleanId, scheduled_release_at: isoRelease },
          session.sessionId
        )
      }
      const created: ExamConfig = {
        ...examConfig,
        examId: cleanId,
        code: cleanId,
        title: newTitle.trim(),
        lifecycleState: 'DRAFT',
        scheduledReleaseAt: isoRelease,
        durationMinutes: Math.max(30, Number(newDuration) || 180),
        targetCentres: Math.max(1, Number(newCentres) || 500),
        targetCandidatePapers: Math.max(3, (Number(newCentres) || 500) * 3),
      }
      setExams((prev) => [created, ...prev])
      setSelectedExamId(created.examId)
      useAegisStore.setState({ examConfig: created })
      if (session) {
        appendAuditEvent(
          session.user.id,
          session.user.role,
          'exam_created',
          'exam',
          created.examId,
          'success',
          `Created examination ${created.examId} (${created.title}) scheduled for ${isoRelease}.`
        )
      }
      pushToast({ title: `Examination ${created.examId} created`, tone: 'success' })
      setCreateOpen(false)
    } catch (err) {
      pushToast({
        title: 'Create Examination Failed',
        description: err instanceof Error ? err.message : 'Backend rejected examination creation.',
        tone: 'critical',
      })
    } finally {
      setBusy(false)
    }
  }

  async function executeTransition() {
    if (!confirmAction || !session) return
    setBusy(true)
    try {
      if (isLive) {
        if (confirmAction.nextState === 'ALLOCATED') {
          await httpExamLifecycle.allocateGroups(activeExam.examId, session.sessionId)
        } else if (confirmAction.nextState === 'SELECTED') {
          await httpExamLifecycle.finalizeSelection(activeExam.examId, session.sessionId)
        } else if (confirmAction.nextState === 'FROZEN') {
          await httpExamLifecycle.freezeAssignments(activeExam.examId, session.sessionId)
        } else if (confirmAction.nextState === 'DISTRIBUTED') {
          await httpExamLifecycle.distributePackages(activeExam.examId, session.sessionId)
        } else if (confirmAction.nextState === 'CLOSED') {
          await httpExamLifecycle.closeExam(activeExam.examId, session.sessionId)
        }
      }
      setExams((prev) =>
        prev.map((ex) =>
          ex.examId === activeExam.examId ? { ...ex, lifecycleState: confirmAction.nextState } : ex
        )
      )
      if (examConfig.examId === activeExam.examId) {
        useAegisStore.setState((s) => ({
          examConfig: { ...s.examConfig, lifecycleState: confirmAction.nextState },
        }))
      }
      appendAuditEvent(
        session.user.id,
        session.user.role,
        `exam_transition_${confirmAction.nextState.toLowerCase()}`,
        'exam',
        activeExam.examId,
        'success',
        `Transitioned ${activeExam.examId} to ${confirmAction.nextState} via ${confirmAction.endpointLabel}.`
      )
      pushToast({
        title: `${activeExam.examId} -> ${confirmAction.nextState}`,
        tone: 'success',
      })
      setConfirmAction(null)
    } catch (err) {
      pushToast({
        title: 'Lifecycle Transition Rejected',
        description: err instanceof Error ? err.message : 'Backend precondition not satisfied.',
        tone: 'critical',
      })
    } finally {
      setBusy(false)
    }
  }

  const currentIdx = LIFECYCLE_ORDER.indexOf(activeExam.lifecycleState ?? 'DRAFT')

  return (
    <div className="space-y-5">
      <PageHeader
        title="Examination Management"
        subtitle="Create examinations, inspect target configurations, and execute confirmed lifecycle transitions."
        badge={<SimulatedBadge label={isLive ? 'Live Exam Lifecycle' : 'Mock Lifecycle Directory'} />}
        actions={
          <Button size="sm" variant="primary" onClick={() => setCreateOpen(true)}>
            <CalendarPlus className="h-3.5 w-3.5" />
            Create Examination
          </Button>
        }
      />

      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1 space-y-5">
          <DataTable
            data={exams}
            searchPlaceholder="Filter examinations by ID or title..."
            onRowClick={(row) => {
              setSelectedExamId(row.examId)
              useAegisStore.setState({ examConfig: row })
            }}
            columns={[
              {
                accessorKey: 'examId',
                header: 'Exam ID',
                cell: (c) => (
                  <span className="font-mono-tech font-semibold text-[#FFD60A]">
                    {String(c.getValue())}
                  </span>
                ),
              },
              { accessorKey: 'title', header: 'Examination Title' },
              {
                accessorKey: 'lifecycleState',
                header: 'State',
                cell: (c) => (
                  <StatusTag tone={String(c.getValue()) === 'CLOSED' ? 'muted' : 'active'}>
                    {String(c.getValue() ?? 'DRAFT')}
                  </StatusTag>
                ),
              },
              {
                accessorKey: 'scheduledReleaseAt',
                header: 'Release T (UTC)',
                cell: (c) => (
                  <span className="font-mono-tech text-xs">
                    {formatTimestamp(String(c.getValue()))}
                  </span>
                ),
              },
              {
                accessorKey: 'targetCentres',
                header: 'Centres',
                cell: (c) => (
                  <span className="font-mono-tech">{formatNumber(Number(c.getValue()))}</span>
                ),
              },
              {
                accessorKey: 'durationMinutes',
                header: 'Duration',
                cell: (c) => <span className="font-mono-tech">{String(c.getValue())} min</span>,
              },
            ]}
          />

          <GlassPanel className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-condensed text-base font-semibold uppercase tracking-[0.06em] text-white">
                  Authorized Lifecycle Controls — {activeExam.examId}
                </h2>
                <p className="text-xs text-[#A1A1AA]">
                  All state transitions require explicit confirmation and respect backend preconditions.
                </p>
              </div>
              <StatusTag tone="active">{activeExam.lifecycleState ?? 'DRAFT'}</StatusTag>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="secondary"
                disabled={currentIdx >= LIFECYCLE_ORDER.indexOf('ALLOCATED')}
                onClick={() =>
                  setConfirmAction({
                    title: `Allocate Candidate Groups (${activeExam.examId})`,
                    description:
                      'Assign disjoint 3-paper groups across registered centres via POST /allocation.',
                    nextState: 'ALLOCATED',
                    endpointLabel: 'POST /allocation',
                  })
                }
              >
                <Layers className="h-3.5 w-3.5" />
                Allocate Groups
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={currentIdx >= LIFECYCLE_ORDER.indexOf('SELECTED')}
                onClick={() =>
                  setConfirmAction({
                    title: `Finalize Blind Selections (${activeExam.examId})`,
                    description:
                      'Lock centre A/B/C selections (applying fallback selections for non-responsive centres) via POST /selection:finalize.',
                    nextState: 'SELECTED',
                    endpointLabel: 'POST /selection:finalize',
                  })
                }
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Finalize Selection
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={currentIdx >= LIFECYCLE_ORDER.indexOf('FROZEN')}
                onClick={() =>
                  setConfirmAction({
                    title: `Freeze Commitments (${activeExam.examId})`,
                    description:
                      'Compute signed Merkle assignment root and freeze centre-to-paper bindings via POST /assignments:freeze.',
                    nextState: 'FROZEN',
                    endpointLabel: 'POST /assignments:freeze',
                  })
                }
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                Freeze Assignments
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={currentIdx >= LIFECYCLE_ORDER.indexOf('DISTRIBUTED')}
                onClick={() =>
                  setConfirmAction({
                    title: `Distribute Encrypted Packages (${activeExam.examId})`,
                    description:
                      'Encrypt and dispatch centre-bound packages via POST /distribute.',
                    nextState: 'DISTRIBUTED',
                    endpointLabel: 'POST /distribute',
                  })
                }
              >
                Distribute Packages
              </Button>
              <Button
                size="sm"
                variant="danger"
                disabled={activeExam.lifecycleState === 'CLOSED'}
                onClick={() =>
                  setConfirmAction({
                    title: `Close Examination (${activeExam.examId})`,
                    description:
                      'Irreversibly close this examination session and seal operational release gates via POST /close.',
                    nextState: 'CLOSED',
                    endpointLabel: 'POST /close',
                  })
                }
              >
                <Lock className="h-3.5 w-3.5" />
                Close Examination
              </Button>
            </div>
          </GlassPanel>
        </div>

        <ContextInspector
          open
          title={activeExam.examId}
          subtitle={`${activeExam.title} · ${activeExam.lifecycleState ?? 'DRAFT'}`}
        >
          <dl className="space-y-2.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-[#A1A1AA]">Scheduled Release T</dt>
              <dd className="font-mono-tech text-white">{formatTimestamp(activeExam.scheduledReleaseAt)}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#A1A1AA]">Duration</dt>
              <dd className="text-white">{activeExam.durationMinutes} minutes</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#A1A1AA]">Target Centres</dt>
              <dd className="font-mono-tech text-white">{formatNumber(activeExam.targetCentres)}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#A1A1AA]">Papers / Centre</dt>
              <dd className="text-white">{activeExam.papersPerCentre} (disjoint)</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#A1A1AA]">Questions / Paper</dt>
              <dd className="text-white">{activeExam.questionsPerPaper} ({activeExam.questionsPerTopic}/topic)</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#A1A1AA]">Max / Setter</dt>
              <dd className="text-white">&lt;= {activeExam.maxQuestionsPerSetter} per paper</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#A1A1AA]">Fairness Limit</dt>
              <dd className="font-mono-tech text-[#FFD60A]">&lt;= {activeExam.maxExpectedScoreSpread.toFixed(2)} spread</dd>
            </div>
          </dl>
        </ContextInspector>
      </div>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Examination"
        subtitle="POST /api/v1/exams · Configure release schedule and target parameters"
        footer={
          <>
            <Button size="sm" variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button size="sm" variant="primary" loading={busy} onClick={handleCreateExam}>
              Create Examination
            </Button>
          </>
        }
      >
        <div className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block text-[#E3E5E8]">Examination Identifier</label>
            <Input value={newId} onChange={(e) => setNewId(e.target.value)} className="font-mono-tech" />
          </div>
          <div>
            <label className="mb-1 block text-[#E3E5E8]">Examination Name</label>
            <Input value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-[#E3E5E8]">Release Time (UTC)</label>
              <Input
                type="datetime-local"
                value={newReleaseAt}
                onChange={(e) => setNewReleaseAt(e.target.value)}
                className="font-mono-tech"
              />
            </div>
            <div>
              <label className="mb-1 block text-[#E3E5E8]">Duration (min)</label>
              <Input
                type="number"
                value={newDuration}
                onChange={(e) => setNewDuration(e.target.value)}
                className="font-mono-tech"
              />
            </div>
            <div>
              <label className="mb-1 block text-[#E3E5E8]">Centres</label>
              <Input
                type="number"
                value={newCentres}
                onChange={(e) => setNewCentres(e.target.value)}
                className="font-mono-tech"
              />
            </div>
          </div>
        </div>
      </Modal>

      <ConfirmationDialog
        open={confirmAction !== null}
        onClose={() => setConfirmAction(null)}
        onConfirm={executeTransition}
        title={confirmAction?.title ?? ''}
        description={confirmAction?.description ?? ''}
        destructive={confirmAction?.nextState === 'CLOSED'}
        confirmLabel={`Confirm ${confirmAction?.nextState ?? ''}`}
        loading={busy}
      />
    </div>
  )
}
