import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Bookmark,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eraser,
  Send,
  ShieldCheck,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { GhostOpticsSurface } from '@/components/security/GhostOpticsSurface'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { mockExamConsoleAdapter } from '@/features/student/examConsoleAdapter'
import { formatDurationSeconds, formatTimestamp } from '@/lib/format'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'
import type { StudentQuestionView } from '@/types/generated/contracts'

export function CandidateExamPage({
  stage = 'instructions',
}: {
  stage?: 'instructions' | 'exam' | 'submit' | 'complete'
}) {
  const navigate = useNavigate()
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const studentSessions = useAegisStore((s) => s.studentSessions)
  const answerQueue = useAegisStore((s) => s.answerQueue)
  const appendAuditEvent = useAegisStore((s) => s.appendAuditEvent)
  const pushToast = useAegisStore((s) => s.pushToast)
  const isLive = getRuntimeConfig().dataMode === 'live'

  const studentSession =
    studentSessions.find((s) => s.studentUserId === session?.user.id) ?? studentSessions[0]
  const sessionId = studentSession?.sessionId ?? 'SES-C001-001'

  const [acknowledgedRules, setAcknowledgedRules] = useState(
    Boolean(studentSession?.declarationAccepted)
  )
  const [currentIdx, setCurrentIdx] = useState(0)
  const [topicFilter, setTopicFilter] = useState('all')
  const [draftAnswers, setDraftAnswers] = useState<Record<string, number | null>>(
    () => studentSession?.answers ?? {}
  )
  const [markedSet, setMarkedSet] = useState<Set<string>>(
    () => new Set(studentSession?.markedForReview ?? [])
  )
  const [offlineSim, setOfflineSim] = useState(false)
  const [pendingQueueCount, setPendingQueueCount] = useState(() =>
    answerQueue.getPendingCount(sessionId)
  )
  const [acknowledgedCount, setAcknowledgedCount] = useState(
    () => Object.keys(studentSession?.answers ?? {}).length
  )
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [confirmSubmitOpen, setConfirmSubmitOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submittedAt, setSubmittedAt] = useState<string | null>(
    studentSession?.submittedAt ?? null
  )
  const startTimerRef = useRef<number | null>(null)

  const questionsQuery = useQuery<StudentQuestionView[]>({
    queryKey: ['candidate-paper', sessionId],
    enabled: Boolean(session),
    queryFn: () => mockExamConsoleAdapter.loadQuestions(session!, sessionId),
  })

  const allQuestions = useMemo(() => questionsQuery.data ?? [], [questionsQuery.data])
  const topics = useMemo(
    () => Array.from(new Set(allQuestions.map((q) => q.topicId))),
    [allQuestions]
  )
  const visibleQuestions = useMemo(() => {
    if (topicFilter === 'all') return allQuestions
    return allQuestions.filter((q) => q.topicId === topicFilter)
  }, [allQuestions, topicFilter])

  const activeQuestion = visibleQuestions[currentIdx] ?? visibleQuestions[0]
  const remainingSeconds = Math.max(
    0,
    (studentSession?.remainingSeconds ?? examConfig.durationMinutes * 60) - elapsedSeconds
  )

  useEffect(() => {
    if (stage !== 'exam') return
    startTimerRef.current = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1)
    }, 1000)
    return () => {
      if (startTimerRef.current) window.clearInterval(startTimerRef.current)
    }
  }, [stage])

  async function handleStartExam() {
    if (!session || !acknowledgedRules) return
    useAegisStore.setState((s) => ({
      studentSessions: s.studentSessions.map((ss) =>
        ss.sessionId === sessionId
          ? {
              ...ss,
              declarationAccepted: true,
              securityState: 'active',
              startedAt: ss.startedAt ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
            }
          : ss
      ),
    }))
    appendAuditEvent(
      session.user.id,
      session.user.role,
      'candidate_session_started',
      'candidate_session',
      sessionId,
      'success',
      `Candidate ${session.user.username} acknowledged examination instructions and began session ${sessionId}.`
    )
    navigate('/candidate/exam')
  }

  async function persistAnswer(questionId: string, optionIndex: number | null) {
    if (!session) return
    setDraftAnswers((prev) => ({ ...prev, [questionId]: optionIndex }))
    answerQueue.enqueue({ sessionId, questionId, optionIndex, markForReview: markedSet.has(questionId) })
    if (!offlineSim) {
      await answerQueue.flush(async (op) => {
        await mockExamConsoleAdapter.persistResponse(
          session,
          op.sessionId,
          op.questionId,
          op.optionIndex,
          op.markForReview
        )
      })
      setAcknowledgedCount(
        Object.values({ ...draftAnswers, [questionId]: optionIndex }).filter((v) => v !== null)
          .length
      )
    }
    setPendingQueueCount(answerQueue.getPendingCount(sessionId))
  }

  async function handleReconnectAndFlush() {
    if (!session) return
    setOfflineSim(false)
    const flushRes = await answerQueue.flush(async (op) => {
      await mockExamConsoleAdapter.persistResponse(
        session,
        op.sessionId,
        op.questionId,
        op.optionIndex,
        op.markForReview
      )
    })
    setPendingQueueCount(answerQueue.getPendingCount(sessionId))
    setAcknowledgedCount(Object.values(draftAnswers).filter((v) => v !== null).length)
    pushToast({
      title: 'Queued Responses Synchronized',
      description: `Synchronized ${flushRes.synced} queued operations (${flushRes.failed} failed).`,
      tone: 'success',
    })
  }

  function toggleMarkForReview(questionId: string) {
    setMarkedSet((prev) => {
      const next = new Set(prev)
      if (next.has(questionId)) next.delete(questionId)
      else next.add(questionId)
      return next
    })
  }

  async function handleFinalSubmit() {
    if (!session) return
    setSubmitting(true)
    try {
      const done = await mockExamConsoleAdapter.finalizeSubmission(session, sessionId)
      const ts = done.submittedAt ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z')
      setSubmittedAt(ts)
      setConfirmSubmitOpen(false)
      navigate('/candidate/complete')
    } catch (err) {
      pushToast({
        title: 'Submission Error',
        description: err instanceof Error ? err.message : 'Unable to submit exam.',
        tone: 'critical',
      })
    } finally {
      setSubmitting(false)
    }
  }

  const answeredCount = Object.values(draftAnswers).filter((v) => v !== null && v !== undefined).length
  const unansweredCount = Math.max(0, allQuestions.length - answeredCount)

  if (stage === 'instructions') {
    return (
      <div className="mx-auto max-w-3xl space-y-5">
        <GlassPanel className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <StatusTag tone="active">EXAMINATION INSTRUCTIONS</StatusTag>
            <span className="font-mono-tech text-xs text-[#A1A1AA]">
              {examConfig.examId} · {session?.user.username}
            </span>
          </div>
          <h1 className="font-condensed text-2xl font-bold uppercase tracking-[0.06em] text-white">
            {examConfig.title}
          </h1>
          <div className="grid gap-3 text-xs sm:grid-cols-3">
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-[#A1A1AA]">Authoritative Duration</span>
              <p className="mt-1 font-doto text-xl font-bold text-[#FFD60A]">
                {examConfig.durationMinutes} MIN
              </p>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-[#A1A1AA]">Loaded Questions</span>
              <p className="mt-1 font-doto text-xl font-bold text-white">
                {allQuestions.length || examConfig.questionsPerPaper}
              </p>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-[#A1A1AA]">Paper Availability</span>
              <p className="mt-1 font-mono-tech text-sm font-semibold text-[#FFD60A]">
                {isLive ? 'LOCAL SERVER READY' : 'MOCK SESSION READY'}
              </p>
            </div>
          </div>

          <ul className="space-y-2 rounded-[10px] border border-white/15 bg-[#080809] p-4 text-xs leading-relaxed text-[#E3E5E8]">
            <li>1. Timing is authoritative from the trusted examination server; browser refresh does not reset remaining duration.</li>
            <li>2. Responses autosave sequentially via <code className="font-mono-tech">AnswerOperationQueue</code> and distinguish locally queued from server-acknowledged states.</li>
            <li>3. Answer keys and scoring criteria are never transmitted to the Candidate client.</li>
            <li>4. No webcam, facial detection, or fingerprint monitoring is used.</li>
          </ul>

          <label className="flex items-start gap-2.5 rounded-[10px] border border-white/20 bg-black p-3 text-xs text-white cursor-pointer">
            <input
              type="checkbox"
              checked={acknowledgedRules}
              onChange={(e) => setAcknowledgedRules(e.target.checked)}
              className="mt-0.5 accent-[#FFD60A]"
            />
            <span>I confirm my Candidate ID ({session?.user.username}) and agree to the examination rules.</span>
          </label>

          <div className="flex justify-end">
            <Button size="md" variant="primary" disabled={!acknowledgedRules} onClick={handleStartExam}>
              <ShieldCheck className="h-4 w-4" />
              Start Examination
            </Button>
          </div>
        </GlassPanel>
      </div>
    )
  }

  if (stage === 'submit') {
    return (
      <div className="mx-auto max-w-2xl space-y-5">
        <GlassPanel className="space-y-5">
          <div className="flex items-center justify-between">
            <h1 className="font-condensed text-2xl font-bold uppercase tracking-[0.06em] text-white">
              Final Submission Confirmation
            </h1>
            <StatusTag tone="outline">SESSION {sessionId}</StatusTag>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-xs text-[#A1A1AA]">Total Questions</span>
              <div className="mt-1"><DotMatrixNumber value={allQuestions.length} size="md" tone="white" /></div>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-xs text-[#A1A1AA]">Answered</span>
              <div className="mt-1"><DotMatrixNumber value={answeredCount} size="md" tone="yellow" /></div>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-xs text-[#A1A1AA]">Unanswered</span>
              <div className="mt-1"><DotMatrixNumber value={unansweredCount} size="md" tone="white" /></div>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-xs text-[#A1A1AA]">Marked Review</span>
              <div className="mt-1"><DotMatrixNumber value={markedSet.size} size="md" tone="yellow" /></div>
            </div>
          </div>

          {pendingQueueCount > 0 && (
            <div className="rounded-[10px] border border-[#FFD60A] bg-[#FFD60A]/10 p-3 text-xs text-[#FFD60A]">
              {pendingQueueCount} response operation(s) are locally queued pending local server acknowledgement. Synchronize before submitting if connectivity is available.
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button size="sm" variant="secondary" onClick={() => navigate('/candidate/exam')}>
              <ChevronLeft className="h-3.5 w-3.5" />
              Return to Examination
            </Button>
            <Button size="md" variant="primary" loading={submitting} onClick={() => setConfirmSubmitOpen(true)}>
              <Send className="h-4 w-4" />
              Submit Examination
            </Button>
          </div>
        </GlassPanel>

        <ConfirmationDialog
          open={confirmSubmitOpen}
          onClose={() => setConfirmSubmitOpen(false)}
          onConfirm={handleFinalSubmit}
          title="Confirm Final Examination Submission"
          description={`Submit ${answeredCount} answered response(s) for ${session?.user.username}? You cannot modify answers after trusted service acknowledgement.`}
          confirmLabel="Confirm Final Submit"
          loading={submitting}
        />
      </div>
    )
  }

  if (stage === 'complete') {
    return (
      <div className="mx-auto max-w-2xl">
        <GlassPanel className="space-y-5">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-[#FFD60A]" />
            <h1 className="font-condensed text-2xl font-bold uppercase tracking-[0.06em] text-white">
              Examination Submission Acknowledged
            </h1>
          </div>
          <div className="grid gap-3 text-xs sm:grid-cols-2">
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-[#A1A1AA]">Candidate ID</span>
              <p className="mt-1 font-mono-tech font-semibold text-white">{session?.user.username}</p>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-[#A1A1AA]">Examination ID</span>
              <p className="mt-1 font-mono-tech font-semibold text-[#FFD60A]">{examConfig.examId}</p>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-[#A1A1AA]">Submission Timestamp</span>
              <p className="mt-1 font-mono-tech text-white">
                {submittedAt ? formatTimestamp(submittedAt) : 'Recorded on local server'}
              </p>
            </div>
            <div className="rounded-[10px] border border-white/15 bg-[#080809] p-3">
              <span className="text-[#A1A1AA]">Submission Reference</span>
              <p className="mt-1 font-mono-tech text-white">SUB-{sessionId}</p>
            </div>
          </div>
          <p className="text-xs text-[#A1A1AA]">
            Scoring keys and evaluation outcomes remain sealed on the backend and are not exposed on the Candidate terminal.
          </p>
          <div className="flex justify-end">
            <Button
              size="sm"
              variant="primary"
              onClick={async () => {
                await getServices().auth.logout(session)
                navigate('/login', { replace: true })
              }}
            >
              Sign Out Securely
            </Button>
          </div>
        </GlassPanel>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {/* Top Examination Status Bar */}
      <GlassPanel className="flex flex-wrap items-center justify-between gap-3 !px-4 !py-3 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5 font-mono-tech text-[#FFD60A]">
            <Clock className="h-4 w-4" />
            <span className="text-base font-bold">{formatDurationSeconds(remainingSeconds)}</span>
          </div>
          <Select
            aria-label="Filter by topic section"
            value={topicFilter}
            onChange={(e) => {
              setTopicFilter(e.target.value)
              setCurrentIdx(0)
            }}
            className="h-8 w-44 text-xs"
          >
            <option value="all">All Sections ({allQuestions.length})</option>
            {topics.map((t) => (
              <option key={t} value={t}>
                Section {t}
              </option>
            ))}
          </Select>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <StatusTag tone={pendingQueueCount > 0 ? 'outline' : 'active'}>
            {pendingQueueCount > 0
              ? `LOCALLY QUEUED: ${pendingQueueCount}`
              : `ACKNOWLEDGED: ${acknowledgedCount}`}
          </StatusTag>
          {offlineSim ? (
            <Button size="xs" variant="primary" onClick={handleReconnectAndFlush}>
              <Wifi className="h-3 w-3" />
              Reconnect &amp; Sync ({pendingQueueCount})
            </Button>
          ) : (
            <Button size="xs" variant="secondary" onClick={() => setOfflineSim(true)}>
              <WifiOff className="h-3 w-3" />
              Simulate Drop
            </Button>
          )}
        </div>
      </GlassPanel>

      <div className="grid gap-5 lg:grid-cols-[1fr_290px]">
        {/* Main Question Area */}
        <GhostOpticsSurface
          mode="watermarked"
          sessionId={sessionId}
          centreId={studentSession?.centreId ?? 'C001'}
          paperId={studentSession?.paperId ?? 'SEALED'}
          examId={examConfig.examId}
          pageOrQuestionRef={activeQuestion?.id ?? 'CANDIDATE-CONSOLE'}
          className="rounded-[22px]"
        >
          <GlassPanel className="space-y-5">
            {activeQuestion ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/15 pb-3">
                  <div className="flex items-center gap-2">
                    <span className="font-doto text-xl font-bold text-[#FFD60A]">
                      Q{String(activeQuestion.questionNumber).padStart(2, '0')}
                    </span>
                    <StatusTag tone="outline">{activeQuestion.sectionName}</StatusTag>
                  </div>
                  <span className="font-mono-tech text-xs text-[#A1A1AA]">
                    Item {currentIdx + 1} of {visibleQuestions.length}
                  </span>
                </div>

                <p className="text-base leading-relaxed text-white">{activeQuestion.stem}</p>

                <div className="space-y-2.5" role="radiogroup" aria-label={`Question ${activeQuestion.questionNumber} options`}>
                  {activeQuestion.options.map((optText, optIdx) => {
                    const selected = draftAnswers[activeQuestion.id] === optIdx
                    return (
                      <button
                        key={optIdx}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        onClick={() => persistAnswer(activeQuestion.id, optIdx)}
                        className={`flex w-full items-start gap-3 rounded-[12px] border px-4 py-3 text-left text-sm transition-colors cursor-pointer ${
                          selected
                            ? 'border-[#FFD60A] bg-[#FFD60A]/12 text-white'
                            : 'border-white/20 bg-[#080809] text-[#E3E5E8] hover:border-white/40'
                        }`}
                      >
                        <span
                          className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-[6px] font-mono-tech text-xs font-bold ${
                            selected
                              ? 'bg-[#FFD60A] text-[#0B0B0C]'
                              : 'border border-white/30 text-[#A1A1AA]'
                          }`}
                        >
                          {String.fromCharCode(65 + optIdx)}
                        </span>
                        <span className="leading-snug">{optText}</span>
                      </button>
                    )
                  })}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/15 pt-4">
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={currentIdx <= 0}
                      onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                    >
                      <ChevronLeft className="h-3.5 w-3.5" />
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => persistAnswer(activeQuestion.id, null)}
                    >
                      <Eraser className="h-3.5 w-3.5" />
                      Clear Response
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => toggleMarkForReview(activeQuestion.id)}
                    >
                      <Bookmark className="h-3.5 w-3.5" />
                      {markedSet.has(activeQuestion.id) ? 'Unmark Review' : 'Mark for Review'}
                    </Button>
                  </div>

                  <Button
                    size="sm"
                    variant="primary"
                    onClick={() => {
                      if (currentIdx < visibleQuestions.length - 1) {
                        setCurrentIdx((i) => i + 1)
                      } else {
                        navigate('/candidate/submit')
                      }
                    }}
                  >
                    {currentIdx < visibleQuestions.length - 1 ? (
                      <>
                        Save &amp; Next <ChevronRight className="h-3.5 w-3.5" />
                      </>
                    ) : (
                      <>
                        Review Submission <Send className="h-3.5 w-3.5" />
                      </>
                    )}
                  </Button>
                </div>
              </>
            ) : (
              <p className="py-8 text-center text-xs text-[#A1A1AA]">Loading candidate paper...</p>
            )}
          </GlassPanel>
        </GhostOpticsSurface>

        {/* Accessible Question Palette */}
        <GlassPanel className="h-fit space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-condensed text-sm font-semibold uppercase tracking-[0.08em] text-[#FFD60A]">
              Question Palette
            </h2>
            <span className="font-mono-tech text-[11px] text-[#A1A1AA]">
              {answeredCount}/{allQuestions.length}
            </span>
          </div>

          <div className="grid grid-cols-5 gap-1.5">
            {visibleQuestions.map((q, idx) => {
              const isCurrent = idx === currentIdx
              const isAnswered = draftAnswers[q.id] !== undefined && draftAnswers[q.id] !== null
              const isMarked = markedSet.has(q.id)
              const symbol = isAnswered && isMarked ? 'AM' : isMarked ? 'M' : isAnswered ? 'A' : ''
              return (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => setCurrentIdx(idx)}
                  aria-label={`Question ${q.questionNumber}${isAnswered ? ' answered' : ' unanswered'}${isMarked ? ' marked for review' : ''}`}
                  className={`flex h-9 flex-col items-center justify-center rounded-[6px] border font-mono-tech text-xs cursor-pointer ${
                    isCurrent
                      ? 'border-[#FFD60A] bg-[#FFD60A] font-bold text-[#0B0B0C]'
                      : isAnswered
                        ? 'border-[#FFD60A]/60 bg-[#FFD60A]/15 text-white'
                        : isMarked
                          ? 'border-dashed border-white/60 bg-black text-white'
                          : 'border-white/20 bg-[#080809] text-[#A1A1AA]'
                  }`}
                >
                  <span>{q.questionNumber}</span>
                  {symbol && <span className="text-[8px] leading-none">{symbol}</span>}
                </button>
              )
            })}
          </div>

          <div className="space-y-1 border-t border-white/15 pt-3 font-mono-tech text-[10px] text-[#A1A1AA]">
            <p>[A] Answered ({answeredCount}) · [M] Marked ({markedSet.size})</p>
            <p>[AM] Answered &amp; Marked · Unanswered ({unansweredCount})</p>
          </div>

          <Button
            size="sm"
            variant="primary"
            className="w-full"
            onClick={() => navigate('/candidate/submit')}
          >
            Proceed to Submission
          </Button>
        </GlassPanel>
      </div>
    </div>
  )
}
