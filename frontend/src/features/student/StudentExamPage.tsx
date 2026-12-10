import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  AlertCircle,
  Bookmark,
  CheckCircle2,
  Clock,
  HelpCircle,
  Maximize2,
  ShieldCheck,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { GhostOpticsSurface } from '@/components/security/GhostOpticsSurface'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Modal } from '@/components/ui/Modal'
import { Skeleton } from '@/components/ui/Skeleton'
import { GhostIdWorkspace } from '@/features/identity/GhostIdWorkspace'
import { FullScreenLockdown } from '@/features/student/FullScreenLockdown'
import { mockExamConsoleAdapter } from '@/features/student/examConsoleAdapter'
import { formatDurationSeconds } from '@/lib/format'
import { browserCaptureProvider } from '@/security/capabilities/captureProtection'
import {
  RuntimeDeviceSecurityProvider,
  type DeviceSecurityReport,
  type ExamStartPolicyGateResult,
} from '@/security/capabilities/deviceSecurityProvider'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'
import type { StudentQuestionView } from '@/types/generated/contracts'

export function StudentExamPage() {
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const studentSessions = useAegisStore((s) => s.studentSessions)
  const pushToast = useAegisStore((s) => s.pushToast)
  const answerQueue = useAegisStore((s) => s.answerQueue)
  const securityPipeline = useAegisStore((s) => s.securityPipeline)

  const studentSession = studentSessions.find((s) => s.studentUserId === session?.user.id)

  const [currentIdx, setCurrentIdx] = useState(0)
  const [draftSelections, setDraftSelections] = useState<Record<string, number | null>>({})
  const [queueTick, setQueueTick] = useState(0)
  const [deviceReport, setDeviceReport] = useState<DeviceSecurityReport | null>(null)
  const [gateResult, setGateResult] = useState<ExamStartPolicyGateResult | null>(null)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [offlineSim, setOfflineSim] = useState(false)
  const [largeText, setLargeText] = useState(false)
  const [accessibilityException, setAccessibilityException] = useState(false)
  const [submitConfirmOpen, setSubmitConfirmOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const incidents = useAegisStore((s) => s.incidents)

  const examRegionRef = useRef<HTMLDivElement | null>(null)

  const sessionId = studentSession?.sessionId
  const securityState = studentSession?.securityState
  const centreId = studentSession?.centreId
  const hallId = studentSession?.hallId
  const terminalId = studentSession?.terminalId
  const remainingSeconds = Math.max(0, (studentSession?.remainingSeconds ?? 10800) - elapsedSeconds)

  const questionsQuery = useQuery<StudentQuestionView[]>({
    queryKey: ['exam-questions', sessionId, securityState],
    enabled: Boolean(session && sessionId && (securityState === 'active' || securityState === 'resumed')),
    queryFn: () => mockExamConsoleAdapter.loadQuestions(session!, sessionId!),
  })
  const questions = useMemo(() => questionsQuery.data ?? [], [questionsQuery.data])
  const questionsLoading = questionsQuery.isLoading

  // Countdown timer when exam is active
  useEffect(() => {
    if (securityState !== 'active' && securityState !== 'resumed') return
    const id = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1)
    }, 1000)
    return () => window.clearInterval(id)
  }, [securityState])

  // Browser capture-protection deterrents
  useEffect(() => {
    if (!session || !sessionId || !centreId || !hallId || !terminalId) return
    if (securityState !== 'active' && securityState !== 'resumed') return

    browserCaptureProvider.enable(examRegionRef.current)
    const unsub = browserCaptureProvider.onSecurityEvent(async (ev) => {
      const result = await securityPipeline.ingest({
        examId: examConfig.examId,
        centreId,
        hallId,
        terminalId,
        sessionId,
        sourceModule: 'GhostShield',
        detectionMethod: 'browser_policy',
        category: ev.kind,
        severity: ev.kind === 'clipboard_blocked' ? 'medium' : 'low',
        observedConfidence: null,
        verificationStatus: 'unverified_observation',
        evidenceRefs: [],
        reviewRequired: true,
        policyMode: deviceReport?.runtime ?? 'browser_dev',
        detail: ev.detail,
      })
      if (result.accepted) {
        await getServices().incidents.reportIncident(session, {
          centreId,
          hallId,
          terminalId,
          sessionId,
          eventType: ev.kind === 'clipboard_blocked' ? 'screenshot_policy_trigger' : 'unexpected_focus_loss',
          detectionMethod: 'browser_policy',
          availableEvidence: ev.detail,
        })
        pushToast({ title: 'Policy Event Logged', description: ev.detail, tone: 'warning' })
      }
    })
    return () => {
      unsub()
      browserCaptureProvider.disable()
    }
  }, [securityState, session, sessionId, centreId, hallId, terminalId, pushToast, securityPipeline, examConfig.examId, deviceReport?.runtime])

  const sections = useMemo(() => {
    const map = new Map<number, { name: string; startIdx: number }>()
    questions.forEach((q, idx) => {
      if (!map.has(q.sectionIndex)) {
        map.set(q.sectionIndex, { name: q.sectionName, startIdx: idx })
      }
    })
    return Array.from(map.entries()).map(([index, info]) => ({ index, ...info }))
  }, [questions])

  if (!session || !studentSession) {
    return (
      <Card>
        <CardContent className="p-6 text-xs text-[var(--aegis-text-secondary)]">
          No active candidate examination session found for this account.
        </CardContent>
      </Card>
    )
  }

  // GhostKill Full-Screen Containment Layout (outside AppShell/ExamLayout)
  if (studentSession.securityState === 'suspended' || studentSession.securityState === 'under_review') {
    const latestIncident = incidents.find((i) => i.sessionId === studentSession.sessionId)
    return (
      <FullScreenLockdown
        studentSession={studentSession}
        incidentId={latestIncident?.incidentId}
        onRequestAssistance={async () => {
          await getServices().incidents.reportIncident(session, {
            centreId: studentSession.centreId,
            hallId: studentSession.hallId,
            terminalId: studentSession.terminalId,
            sessionId: studentSession.sessionId,
            eventType: 'assistance_request',
            detectionMethod: 'invigilator_report',
            availableEvidence: 'Candidate requested assistance from GhostKill containment screen.',
          })
          pushToast({ title: 'Invigilator Assistance Requested', tone: 'info' })
        }}
        onSignOut={async () => {
          await getServices().auth.logout(session)
        }}
      />
    )
  }

  // Recovery Authorized Screen
  if (studentSession.securityState === 'recovery_authorized') {
    return (
      <div className="mx-auto max-w-xl py-10">
        <Card className="border-[#22C55E]/40">
          <CardHeader>
            <CardTitle>Session Recovery Authorized</CardTitle>
            <Badge tone="success">READY TO RESUME</Badge>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <p className="text-[var(--aegis-text-secondary)]">
              Your invigilator has authorized resumption of session{' '}
              <span className="font-mono-tech">{studentSession.sessionId}</span>. Your{' '}
              {Object.keys(studentSession.answers).length} saved answer(s) are intact.
            </p>
            <Button
              variant="primary"
              onClick={async () => {
                await getServices().exam.resumeAfterRecovery(session, studentSession.sessionId)
                pushToast({ title: 'Session Resumed', tone: 'success' })
              }}
            >
              Resume Examination
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }

  // Submitted Acknowledgement
  if (studentSession.securityState === 'submitted' || studentSession.securityState === 'expired') {
    return (
      <div className="mx-auto max-w-xl py-10">
        <Card className="border-[#22C55E]/40">
          <CardHeader>
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-[#22C55E]" />
              <CardTitle>
                {studentSession.securityState === 'expired'
                  ? 'Examination Time Expired — Responses Recorded'
                  : 'Examination Submitted Successfully'}
              </CardTitle>
            </div>
            <Badge tone="success">{studentSession.securityState.toUpperCase()}</Badge>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <p className="text-[var(--aegis-text-secondary)]">
              Candidate Reference:{' '}
              <span className="font-mono-tech font-semibold text-[var(--aegis-text-primary)]">
                {studentSession.candidateRef}
              </span>
            </p>
            <p className="text-[var(--aegis-text-secondary)]">
              Questions Answered: <strong>{Object.keys(studentSession.answers).length}</strong> /{' '}
              {questions.length || 18}
            </p>
            <p className="text-[var(--aegis-text-secondary)]">
              Submitted At:{' '}
              <span className="font-mono-tech">{studentSession.submittedAt ?? 'Recorded'}</span>
            </p>
          </CardContent>
        </Card>
      </div>
    )
  }

  // Pre-exam Onboarding Gates (Identity -> Device -> Declaration -> Start)
  if (studentSession.securityState === 'ready' || studentSession.securityState === 'initializing') {
    return (
      <div className="mx-auto max-w-4xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--aegis-border)] pb-3">
          <div>
            <h1 className="font-display text-lg font-semibold text-[var(--aegis-text-primary)]">
              {examConfig.title}
            </h1>
            <p className="font-mono-tech text-xs text-[var(--aegis-text-secondary)]">
              Candidate: {studentSession.candidateRef} · Centre: {studentSession.centreId} · Terminal:{' '}
              {studentSession.terminalId}
            </p>
          </div>
          <Badge tone="intel">PRE-EXAMINATION CHECKS</Badge>
        </div>

        {/* Step 1: Identity */}
        <Card>
          <CardHeader>
            <CardTitle>1. Candidate Identity Verification</CardTitle>
            <Badge tone={studentSession.identityVerified ? 'success' : 'warning'}>
              {studentSession.identityVerified ? 'Verified' : 'Required'}
            </Badge>
          </CardHeader>
          <CardContent>
            {studentSession.identityVerified ? (
              <p className="text-xs text-[#4ADE80]">
                Identity verified for {studentSession.candidateRef}.
              </p>
            ) : (
              <div className="space-y-3">
                <GhostIdWorkspace
                  embedded
                  defaultTab="aadhaar"
                  onVerified={async () => {
                    await getServices().exam.completeVerificationAndChecks(
                      session,
                      studentSession.sessionId,
                      'identity'
                    )
                  }}
                />
                <Button
                  size="xs"
                  variant="outline"
                  onClick={() =>
                    getServices().exam.completeVerificationAndChecks(
                      session,
                      studentSession.sessionId,
                      'identity'
                    )
                  }
                >
                  Confirm Supervised Verification (Demo)
                </Button>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Step 2: Device Checks */}
        <Card>
          <CardHeader>
            <CardTitle>2. Pre-Examination System & Capability Check</CardTitle>
            <Badge tone={studentSession.deviceChecked ? 'success' : 'neutral'}>
              {studentSession.deviceChecked ? 'Checked' : 'Pending'}
            </Badge>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="space-y-1 text-[var(--aegis-text-secondary)]">
              <p>
                Environment:{' '}
                {deviceReport?.runtime === 'electron_native'
                  ? `Native Electron (${deviceReport.platform})`
                  : 'Browser Development Mode (Native OS capture exclusion: Unavailable)'}
              </p>
              <p>Console Adapter: {mockExamConsoleAdapter.adapterName}</p>
              {gateResult && (
                <p className="text-[11px] text-[var(--aegis-text-muted)]">
                  Policy Gate: {gateResult.allowed ? 'Allowed' : 'Blocked'} ·{' '}
                  {gateResult.devExceptionApplied
                    ? `Dev exception applied (${gateResult.missingMandatory.length} unverified native capability checks)`
                    : 'All mandatory capabilities verified'}
                </p>
              )}
            </div>
            <Button
              size="sm"
              variant={studentSession.deviceChecked ? 'secondary' : 'primary'}
              onClick={async () => {
                const provider = new RuntimeDeviceSecurityProvider()
                const report = await provider.inspect()
                const gate = provider.evaluateExamStartGate(report, true)
                setDeviceReport(report)
                setGateResult(gate)
                if (gate.allowed) {
                  await getServices().exam.completeVerificationAndChecks(
                    session,
                    studentSession.sessionId,
                    'device'
                  )
                }
              }}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {studentSession.deviceChecked ? 'Checks Completed' : 'Run System Check'}
            </Button>
          </CardContent>
        </Card>

        {/* Step 3: Declaration & Start */}
        <Card>
          <CardHeader>
            <CardTitle>3. Examination Instructions & Candidate Declaration</CardTitle>
            <Badge tone={studentSession.declarationAccepted ? 'success' : 'neutral'}>
              {studentSession.declarationAccepted ? 'Accepted' : 'Pending'}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <ul className="list-disc space-y-1 pl-4 text-[var(--aegis-text-secondary)]">
              <li>Duration: {examConfig.durationMinutes} minutes. Questions are watermarked to your session.</li>
              <li>Answers autosave through the VerteX AEGIS ExamConsoleAdapter.</li>
              <li>Unexpected focus loss or policy triggers are logged for invigilator review.</li>
            </ul>
            <div className="flex flex-wrap gap-2">
              {!studentSession.declarationAccepted && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    getServices().exam.completeVerificationAndChecks(
                      session,
                      studentSession.sessionId,
                      'declaration'
                    )
                  }
                >
                  I Accept Examination Rules
                </Button>
              )}
              <Button
                size="sm"
                variant="primary"
                disabled={
                  !studentSession.identityVerified ||
                  !studentSession.deviceChecked ||
                  !studentSession.declarationAccepted
                }
                onClick={async () => {
                  await getServices().exam.startExam(session, studentSession.sessionId)
                }}
              >
                Start Authorized Examination
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  // Active Exam Console
  const currentQuestion = questions[currentIdx]
  const activeSelection = currentQuestion
    ? draftSelections[currentQuestion.id] !== undefined
      ? draftSelections[currentQuestion.id]
      : studentSession.answers[currentQuestion.id] ?? null
    : null
  const answeredCount = Object.keys(studentSession.answers).length
  const pendingOps =
    queueTick >= 0
      ? answerQueue
          .getAll()
          .filter((op) => op.sessionId === studentSession.sessionId && op.status !== 'acked')
      : []
  const queuedCount = pendingOps.length

  async function toggleOfflineSimulation() {
    const nextOffline = !offlineSim
    setOfflineSim(nextOffline)
    if (!nextOffline && session && studentSession && queuedCount > 0) {
      const res = await answerQueue.flush(async (op) => {
        await mockExamConsoleAdapter.persistResponse(
          session,
          op.sessionId,
          op.questionId,
          op.optionIndex,
          op.markForReview
        )
      })
      setQueueTick((t) => t + 1)
      pushToast({
        title: `Reconnected — Synced ${res.synced} queued response(s)`,
        tone: res.failed > 0 ? 'warning' : 'success',
      })
    }
  }

  async function handleSaveAndNext() {
    if (!currentQuestion || !session || !studentSession) return
    setSaving(true)
    try {
      if (offlineSim) {
        answerQueue.enqueue({
          sessionId: studentSession.sessionId,
          questionId: currentQuestion.id,
          optionIndex: activeSelection,
        })
        setQueueTick((t) => t + 1)
        pushToast({
          title: 'Saved to local offline queue',
          description: 'Will sync automatically when connectivity is restored.',
          tone: 'warning',
        })
      } else {
        await mockExamConsoleAdapter.persistResponse(
          session,
          studentSession.sessionId,
          currentQuestion.id,
          activeSelection
        )
      }
      if (currentIdx < questions.length - 1) setCurrentIdx(currentIdx + 1)
    } finally {
      setSaving(false)
    }
  }

  async function handleClear() {
    if (!currentQuestion || !session || !studentSession) return
    setDraftSelections((prev) => ({ ...prev, [currentQuestion.id]: null }))
    if (offlineSim) {
      answerQueue.enqueue({
        sessionId: studentSession.sessionId,
        questionId: currentQuestion.id,
        optionIndex: null,
      })
      setQueueTick((t) => t + 1)
    } else {
      await mockExamConsoleAdapter.persistResponse(session, studentSession.sessionId, currentQuestion.id, null)
    }
  }

  async function handleToggleMarkReview() {
    if (!currentQuestion || !session || !studentSession) return
    const already = studentSession.markedForReview.includes(currentQuestion.id)
    await mockExamConsoleAdapter.persistResponse(
      session,
      studentSession.sessionId,
      currentQuestion.id,
      activeSelection,
      !already
    )
  }

  return (
    <div ref={examRegionRef} className="space-y-4">
      {/* Exam Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] px-4 py-2.5">
        <div>
          <p className="text-sm font-semibold text-[var(--aegis-text-primary)]">{examConfig.title}</p>
          <p className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
            {studentSession.candidateRef} · {studentSession.centreId} · {studentSession.sessionId}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="xs"
            variant="outline"
            onClick={() => setLargeText((v) => !v)}
            title="Toggle larger text for accessibility"
          >
            {largeText ? 'Text: Large' : 'Text: Standard'}
          </Button>
          <Button
            size="xs"
            variant={offlineSim ? 'danger' : 'outline'}
            onClick={toggleOfflineSimulation}
          >
            {offlineSim ? <WifiOff className="h-3 w-3" /> : <Wifi className="h-3 w-3" />}
            {offlineSim ? `Offline (${queuedCount} queued)` : 'Online'}
          </Button>
          <Button
            size="xs"
            variant="outline"
            onClick={() => {
              if (document.fullscreenElement) {
                document.exitFullscreen().catch(() => {})
              } else {
                examRegionRef.current?.requestFullscreen().catch(() => {})
              }
            }}
          >
            <Maximize2 className="h-3 w-3" />
            Fullscreen
          </Button>
          <Button
            size="xs"
            variant="outline"
            onClick={async () => {
              await getServices().incidents.reportIncident(session, {
                centreId: studentSession.centreId,
                hallId: studentSession.hallId,
                terminalId: studentSession.terminalId,
                sessionId: studentSession.sessionId,
                eventType: 'assistance_request',
                detectionMethod: 'invigilator_report',
                availableEvidence: 'Candidate requested emergency invigilator assistance.',
              })
              pushToast({ title: 'Invigilator Assistance Requested', tone: 'info' })
            }}
          >
            <HelpCircle className="h-3 w-3" />
            Assistance
          </Button>
          <div className="flex items-center gap-1.5 rounded-[5px] border border-[#FF6B2B]/40 bg-[#FF6B2B]/10 px-2.5 py-1 font-mono-tech text-xs font-semibold text-[#FF6B2B]">
            <Clock className="h-3.5 w-3.5" />
            {formatDurationSeconds(remainingSeconds)}
          </div>
        </div>
      </div>

      {/* Section Navigation */}
      {sections.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {sections.map((sec) => {
            const isActive = currentQuestion?.sectionIndex === sec.index
            return (
              <Button
                key={sec.index}
                size="xs"
                variant={isActive ? 'intel' : 'outline'}
                onClick={() => setCurrentIdx(sec.startIdx)}
              >
                {sec.name}
              </Button>
            )
          })}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
        {/* Question Area */}
        <GhostOpticsSurface
          mode={accessibilityException ? 'standard' : 'watermarked'}
          examId={studentSession.examId}
          centreId={studentSession.centreId}
          paperId={studentSession.paperId}
          sessionId={studentSession.sessionId}
          terminalId={studentSession.terminalId}
          pageOrQuestionRef={currentQuestion?.id ?? 'Q0001'}
          restrictSelection
        >
          <div className="space-y-5 p-5">
            {questionsLoading ? (
              <div className="space-y-3 py-6">
                <Skeleton className="h-5 w-48" />
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : currentQuestion ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--aegis-border)] pb-3">
                  <div>
                    <Badge tone="intel">{currentQuestion.sectionName}</Badge>
                    <h2 className="mt-1.5 text-sm font-semibold text-[var(--aegis-text-primary)]">
                      Question {currentQuestion.questionNumber} of {questions.length}
                    </h2>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone="neutral" mono>
                      Policy: {accessibilityException ? 'Standard (Accessibility)' : 'Watermarked'}
                    </Badge>
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={() => setAccessibilityException((v) => !v)}
                    >
                      {accessibilityException ? 'Restore Policy' : 'Accessibility Exception'}
                    </Button>
                  </div>
                </div>

                <p className={largeText ? 'text-base leading-relaxed' : 'text-sm leading-relaxed'}>
                  {currentQuestion.stem}
                </p>

                <div className="space-y-2">
                  {currentQuestion.options.map((opt, idx) => {
                    const checked = activeSelection === idx
                    return (
                      <label
                        key={idx}
                        className={`flex cursor-pointer items-center gap-3 rounded-[6px] border px-3.5 py-2.5 transition-colors ${
                          checked
                            ? 'border-[#FF6B2B] bg-[#FF6B2B]/10'
                            : 'border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] hover:bg-[var(--aegis-bg-elevated)]'
                        } ${largeText ? 'text-sm' : 'text-xs'}`}
                      >
                        <input
                          type="radio"
                          name={`q-${currentQuestion.id}`}
                          checked={checked}
                          onChange={() =>
                            setDraftSelections((prev) => ({ ...prev, [currentQuestion.id]: idx }))
                          }
                          className="accent-[#FF6B2B]"
                        />
                        <span className="font-mono-tech font-semibold text-[var(--aegis-text-muted)]">
                          {String.fromCharCode(65 + idx)}.
                        </span>
                        <span>{opt}</span>
                      </label>
                    )
                  })}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--aegis-border)] pt-4">
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={currentIdx === 0}
                      onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                    >
                      Previous
                    </Button>
                    <Button size="sm" variant="ghost" onClick={handleClear}>
                      Clear Response
                    </Button>
                    <Button size="sm" variant="outline" onClick={handleToggleMarkReview}>
                      <Bookmark className="h-3.5 w-3.5" />
                      {studentSession.markedForReview.includes(currentQuestion.id)
                        ? 'Unmark Review'
                        : 'Mark for Review'}
                    </Button>
                  </div>
                  <Button size="sm" variant="primary" loading={saving} onClick={handleSaveAndNext}>
                    Save & Next
                  </Button>
                </div>
              </>
            ) : (
              <div className="py-12 text-center text-xs text-[var(--aegis-text-muted)]">
                No examination items loaded.
              </div>
            )}
          </div>
        </GhostOpticsSurface>

        {/* Question Palette */}
        <Card className="h-fit">
          <CardHeader>
            <CardTitle>Question Palette</CardTitle>
            <span className="font-mono-tech text-xs text-[var(--aegis-text-secondary)]">
              {answeredCount}/{questions.length}
            </span>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-6 gap-1.5">
              {questions.map((q, idx) => {
                const queuedOp = pendingOps.some((op) => op.questionId === q.id && op.optionIndex !== null)
                const answered = studentSession.answers[q.id] !== undefined || queuedOp
                const marked = studentSession.markedForReview.includes(q.id)
                const active = idx === currentIdx
                return (
                  <button
                    key={q.id}
                    type="button"
                    onClick={() => setCurrentIdx(idx)}
                    className={`h-8 rounded-[5px] border font-mono-tech text-xs cursor-pointer ${
                      active ? 'ring-2 ring-[#38BDF8]' : ''
                    } ${
                      marked
                        ? 'border-[#F59E0B]/60 bg-[#F59E0B]/20 text-[#FBBF24]'
                        : answered
                          ? 'border-[#22C55E]/60 bg-[#22C55E]/20 text-[#4ADE80]'
                          : 'border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] text-[var(--aegis-text-secondary)]'
                    }`}
                  >
                    {idx + 1}
                  </button>
                )
              })}
            </div>

            <div className="space-y-1 text-[11px] text-[var(--aegis-text-secondary)]">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-xs border border-[#22C55E] bg-[#22C55E]/40" />
                <span>Answered ({answeredCount})</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-xs border border-[#F59E0B] bg-[#F59E0B]/40" />
                <span>Marked for Review ({studentSession.markedForReview.length})</span>
              </div>
            </div>

            <Button
              variant="primary"
              size="sm"
              className="w-full"
              onClick={() => setSubmitConfirmOpen(true)}
            >
              Submit Examination
            </Button>
          </CardContent>
        </Card>
      </div>

      <Modal
        open={submitConfirmOpen}
        onClose={() => setSubmitConfirmOpen(false)}
        title="Confirm Final Examination Submission"
        subtitle="Once submitted, answers cannot be modified."
        size="sm"
        footer={
          <>
            <Button size="sm" variant="outline" onClick={() => setSubmitConfirmOpen(false)}>
              Return to Exam
            </Button>
            <Button
              size="sm"
              variant="primary"
              onClick={async () => {
                await mockExamConsoleAdapter.finalizeSubmission(session, studentSession.sessionId)
                setSubmitConfirmOpen(false)
              }}
            >
              Confirm Submit
            </Button>
          </>
        }
      >
        <div className="space-y-2 text-xs text-[var(--aegis-text-secondary)]">
          <div className="flex items-center gap-2 text-[var(--aegis-text-primary)]">
            <AlertCircle className="h-4 w-4 text-[#F59E0B]" />
            <span>
              You have answered <strong>{answeredCount}</strong> of{' '}
              <strong>{questions.length}</strong> questions.
            </span>
          </div>
          <p>Marked for review: {studentSession.markedForReview.length}</p>
        </div>
      </Modal>
    </div>
  )
}
