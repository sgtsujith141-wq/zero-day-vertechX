import { useEffect, useMemo, useRef, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { Cpu, Loader2, Play, RefreshCw, Scale } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Tabs } from '@/components/ui/Tabs'
import { getRuntimeConfig } from '@/services/config'
import { getServices } from '@/services/factory'
import { ApiHttpError, httpExamLifecycle } from '@/services/http/httpServices'
import { useAegisStore } from '@/stores/aegisStore'
import type { PaperSummary, QuestionItem } from '@/types/generated/contracts'

export function GhostForgePage() {
  const navigate = useNavigate()
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const topicRequirements = useAegisStore((s) => s.topicRequirements)
  const questions = useAegisStore((s) => s.questions)
  const papers = useAegisStore((s) => s.papers)
  const fairness = useAegisStore((s) => s.fairnessReport)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [tab, setTab] = useState('overview')
  const [running, setRunning] = useState(false)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [generationStatus, setGenerationStatus] = useState<{
    state: 'idle' | 'running' | 'completed' | 'timeout' | 'error'
    message: string
  }>({ state: 'idle', message: '' })
  const runLockRef = useRef(false)
  const isLiveMode = getRuntimeConfig().dataMode === 'live'

  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1)
    }, 1000)
    return () => window.clearInterval(timer)
  }, [running])

  const difficultyHistogram = useMemo(() => {
    const buckets = [
      { range: '[-2.5, -1.5)', count: 0 },
      { range: '[-1.5, -0.5)', count: 0 },
      { range: '[-0.5, 0.5)', count: 0 },
      { range: '[0.5, 1.5)', count: 0 },
      { range: '[1.5, 2.5]', count: 0 },
    ]
    for (const q of questions) {
      if (q.difficultyB < -1.5) buckets[0].count += 1
      else if (q.difficultyB < -0.5) buckets[1].count += 1
      else if (q.difficultyB < 0.5) buckets[2].count += 1
      else if (q.difficultyB < 1.5) buckets[3].count += 1
      else buckets[4].count += 1
    }
    return buckets
  }, [questions])

  const questionColumns = useMemo<ColumnDef<QuestionItem, unknown>[]>(
    () => [
      { accessorKey: 'id', header: 'ID', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
      { accessorKey: 'topicId', header: 'Topic', cell: (c) => <Badge tone="intel" mono>{String(c.getValue())}</Badge> },
      { accessorKey: 'setterName', header: 'Setter' },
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
      {
        accessorKey: 'stem',
        header: 'Synthetic Stem',
        cell: (c) => <span className="line-clamp-1 max-w-md">{String(c.getValue())}</span>,
      },
    ],
    []
  )

  const paperColumns = useMemo<ColumnDef<PaperSummary, unknown>[]>(
    () => [
      { accessorKey: 'paperId', header: 'Paper ID', cell: (c) => <span className="font-mono-tech font-semibold">{String(c.getValue())}</span> },
      { accessorKey: 'questionCount', header: 'Questions' },
      { accessorKey: 'maxSetterContribution', header: 'Max/Setter' },
      {
        accessorKey: 'meanDifficulty',
        header: 'Mean b',
        cell: (c) => <span className="font-mono-tech">{Number(c.getValue()).toFixed(2)}</span>,
      },
      {
        accessorKey: 'expectedScoreSpread',
        header: 'Spread',
        cell: (c) => {
          const v = Number(c.getValue())
          return (
            <span className={`font-mono-tech font-semibold ${v <= 0.5 ? 'text-[#FFD60A]' : 'text-[#FFFFFF]'}`}>
              {v.toFixed(3)}
            </span>
          )
        },
      },
      {
        accessorKey: 'constraintCompliant',
        header: 'Constraints',
        cell: (c) => (
          <Badge tone={c.getValue() ? 'success' : 'critical'}>
            {c.getValue() ? 'Compliant' : 'Violation'}
          </Badge>
        ),
      },
      {
        accessorKey: 'fingerprintHash',
        header: 'Fingerprint',
        cell: (c) => <span className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">{String(c.getValue())}</span>,
      },
    ],
    []
  )

  async function triggerGeneration(simulateFailure: boolean) {
    if (!session || running || runLockRef.current) return
    runLockRef.current = true
    setElapsedSeconds(0)
    setRunning(true)
    setGenerationStatus({
      state: 'running',
      message: isLiveMode
        ? 'Executing GhostForge constraint solver against live backend (papers:generate)...'
        : 'Running constrained synthetic generation & Rasch calibration...',
    })
    try {
      const res = await getServices().generation.runGeneration(session, simulateFailure)
      setGenerationStatus({
        state: 'completed',
        message: res.fairness.passed
          ? `Generation verified · spread ${res.fairness.observedMaxSpread.toFixed(2)} (limit ${res.fairness.maxPermittedSpread.toFixed(2)}).`
          : `Fairness constraint violation · spread ${res.fairness.observedMaxSpread.toFixed(2)} exceeds ${res.fairness.maxPermittedSpread.toFixed(2)}.`,
      })
      pushToast({
        title: res.fairness.passed ? 'GhostForge Run Passed' : 'GhostForge Fairness Violation',
        description: `Observed spread: ${res.fairness.observedMaxSpread.toFixed(2)} (max ${res.fairness.maxPermittedSpread.toFixed(2)})`,
        tone: res.fairness.passed ? 'success' : 'warning',
      })
    } catch (err) {
      const isTimeout = err instanceof ApiHttpError && err.isTimeout
      setGenerationStatus({
        state: isTimeout ? 'timeout' : 'error',
        message: isTimeout
          ? 'Request timed out without automatic retry. Refresh paper analytics to inspect backend completion state.'
          : err instanceof Error
            ? err.message
            : 'Paper generation request failed.',
      })
      pushToast({
        title: isTimeout ? 'Generation Request Timed Out' : 'GhostForge Error',
        description: err instanceof Error ? err.message : 'Unable to complete paper generation.',
        tone: 'critical',
      })
    } finally {
      runLockRef.current = false
      setRunning(false)
    }
  }

  async function refreshPaperAnalytics() {
    if (!session || running) return
    if (!isLiveMode) {
      pushToast({
        title: 'Synthetic Analytics Synced',
        description: `${papers.length} papers · latest spread ${fairness.observedMaxSpread.toFixed(2)}.`,
        tone: 'info',
      })
      return
    }
    try {
      await httpExamLifecycle.getPaperAnalytics(examConfig.examId)
      pushToast({
        title: 'Live Analytics Refreshed',
        description: 'Paper generation analytics retrieved from backend.',
        tone: 'success',
      })
    } catch (err) {
      pushToast({
        title: 'Analytics Unavailable',
        description: err instanceof Error ? err.message : 'Failed to load backend paper analytics.',
        tone: 'warning',
      })
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostForge Paper Generation Workspace"
        subtitle="Frontend console for Member 2's constrained paper generation & Rasch calibration engine."
        badge={<SimulatedBadge label={isLiveMode ? 'Live Engine Adapter' : 'Mock Engine Adapter'} />}
        actions={
          <>
            <Button size="sm" variant="outline" disabled={running} onClick={refreshPaperAnalytics}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Analytics
            </Button>
            <Button size="sm" variant="outline" onClick={() => navigate('/fairness')}>
              <Scale className="h-3.5 w-3.5" />
              Fairness Analytics
            </Button>
            <Button size="sm" variant="danger" disabled={running} loading={running} onClick={() => triggerGeneration(true)}>
              Simulate Fairness Failure
            </Button>
            <Button size="sm" variant="primary" disabled={running} loading={running} onClick={() => triggerGeneration(false)}>
              <Play className="h-3.5 w-3.5" />
              {running ? 'Generating...' : 'Run Compliant Generation'}
            </Button>
          </>
        }
      />

      {generationStatus.state !== 'idle' && (
        <GlassPanel
          role="status"
          aria-live="polite"
          className="flex flex-wrap items-center justify-between gap-3 border-[rgba(255,214,10,0.42)] !p-3.5"
        >
          <div className="flex items-center gap-2.5 text-xs text-white">
            {running && <Loader2 className="h-4 w-4 animate-spin text-[#FFD60A]" aria-hidden="true" />}
            <span>{generationStatus.message}</span>
          </div>
          <span className="font-mono-tech text-[11px] uppercase tracking-[0.06em] text-[#FFD60A]">
            {running ? `ELAPSED ${elapsedSeconds}s · LOCK ACTIVE` : generationStatus.state.toUpperCase()}
          </span>
        </GlassPanel>
      )}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile label="Target Bank" value="3,000" target={`${examConfig.targetTopics} topics`} tone="accent" icon={<Cpu className="h-4 w-4" />} />
        <MetricTile label="Questions / Paper" value={examConfig.questionsPerPaper} target="9 per topic" tone="intel" />
        <MetricTile label="Max / Setter" value={`≤ ${examConfig.maxQuestionsPerSetter}`} target="40 setters" tone="default" />
        <MetricTile
          label="Latest Spread"
          value={fairness.observedMaxSpread.toFixed(2)}
          target={`≤ ${fairness.maxPermittedSpread.toFixed(2)}`}
          tone={fairness.passed ? 'success' : 'critical'}
        />
      </div>

      <Tabs
        activeTab={tab}
        onChange={setTab}
        tabs={[
          { id: 'overview', label: 'Topic & Difficulty Distribution' },
          { id: 'questions', label: 'Question Bank Sample', count: questions.length },
          { id: 'papers', label: 'Generated Candidate Papers', count: papers.length },
        ]}
      />

      {tab === 'overview' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Topic Bank Capacity (10 Topics)</CardTitle>
                <CardDescription>Target 300 questions/topic · 9 questions/paper</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={topicRequirements}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#242427" />
                  <XAxis dataKey="topicId" stroke="#94A3B8" fontSize={11} />
                  <YAxis stroke="#94A3B8" fontSize={11} domain={[0, 320]} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#080809', borderColor: '#242427', fontSize: 12 }}
                  />
                  <Bar dataKey="currentBankQuestions" fill="#FFD60A" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Rasch Difficulty (b) Histogram</CardTitle>
                <CardDescription>Distribution across {questions.length} synthetic fixture items</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={difficultyHistogram}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#242427" />
                  <XAxis dataKey="range" stroke="#94A3B8" fontSize={11} />
                  <YAxis stroke="#94A3B8" fontSize={11} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#080809', borderColor: '#242427', fontSize: 12 }}
                  />
                  <Bar dataKey="count" fill="#FFD60A" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === 'questions' && (
        <DataTable
          data={questions}
          columns={questionColumns}
          searchPlaceholder="Search synthetic questions by topic, setter, or stem..."
        />
      )}

      {tab === 'papers' && (
        <DataTable
          data={papers}
          columns={paperColumns}
          searchPlaceholder="Filter candidate papers by ID or fingerprint..."
        />
      )}
    </div>
  )
}
