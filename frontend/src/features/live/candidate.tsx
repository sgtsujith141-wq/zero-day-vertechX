/**
 * Candidate live examination. Talks ONLY to this centre's examination server (works with the central link
 * disconnected). The paper is unavailable until the centre server has decrypted it after authorised release.
 * Answers are saved on the centre server. Saves that fail are queued, persisted in this browser's
 * localStorage (question id, display label and seq only: never question or option text) and retried, so a
 * reload, crash or lost link on this terminal does not lose them. The deadline comes from the centre server
 * and is enforced there: an answer that has not reached the centre server by the deadline is not accepted.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Bookmark, CheckCircle2, ChevronLeft, ChevronRight, Clock, Send, Wifi, WifiOff } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
import { ErrorState } from '@/components/shared/ErrorState'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { LoadingState } from '@/components/shared/LoadingState'
import { Button } from '@/components/ui/Button'
import { SectionTitle, Tag } from '@/features/live/kit'
import { formatDurationSeconds } from '@/lib/format'
import { useLocalStatus } from '@/services/live/hooks'
import { describeError, localFetch } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'
import { loadPending, savePending, type PendingAnswer } from './pendingQueue'

interface PaperQ {
  question_id: string
  topic_id: string
  stem: string
  options: Array<{ display_label: string; text: string }>
  answered: boolean
  selected_display_label: string | null
}
interface PaperView {
  candidate_id: string
  questions: PaperQ[]
  duration_minutes: number
  deadline_at: string | null
  server_time: string
  submitted_at: string | null
}

type Stage = 'instructions' | 'exam' | 'submit' | 'complete'


function usePaper(sid: string | undefined) {
  return useQuery({
    queryKey: ['live', 'paper', sid],
    queryFn: () => localFetch<PaperView>(`/local/v1/sessions/${sid}/paper`),
    enabled: Boolean(sid),
    retry: false,
    refetchInterval: (q) => (q.state.error ? 5000 : false), // waits for release without hammering
    staleTime: Infinity,
  })
}

export function LiveCandidateExam({ stage }: { stage: Stage }) {
  const sid = useAegisStore((s) => s.session?.sessionId)
  const paper = usePaper(sid)
  const status = useLocalStatus()
  const navigate = useNavigate()

  if (stage === 'instructions' || (paper.error && stage !== 'complete')) {
    return (
      <div className="mx-auto max-w-3xl space-y-5 p-6">
        <GlassPanel>
          <SectionTitle>Instructions</SectionTitle>
          <ul className="list-disc space-y-1 pl-5 text-sm text-[#E3E5E8]">
            <li>Each question has four options; choose one. Every question carries one mark. There is no negative marking.</li>
            <li>Your answers are saved on this centre's examination server as you go. You may change them until you submit.</li>
            <li>Use “Mark for review” to flag questions to revisit; marks are only a reminder for you.</li>
            <li>The timer is set by the centre server. When time is over, answers can no longer be changed.</li>
            <li>Your question and option order is unique to you.</li>
            <li>If this terminal loses its connection, your answers are kept on it and saved when the connection returns. Only answers that reach the centre server before the deadline count.</li>
            <li>If this terminal fails, sign in on another terminal with the same candidate ID and PIN: your saved answers are there, and the old terminal stops working.</li>
            <li>A failure of the central authority's network after release does not affect you: you work only with this centre's server.</li>
          </ul>
          <div className="mt-4 text-xs text-[#A1A1AA]">
            Centre server: {status.data ? `${status.data.centre_id} · stage ${status.data.stage}` : status.error ? 'unreachable' : '…'}
          </div>
          {paper.error ? (
            <p className="mt-4 text-sm text-[#FFD60A]">
              The paper is not available yet: {describeError(paper.error)}. This page checks again every 5 seconds.
            </p>
          ) : paper.isLoading ? (
            <p className="mt-4 text-sm text-[#A1A1AA]">Checking whether the paper has been released…</p>
          ) : (
            <Button className="mt-4" variant="primary" onClick={() => navigate('/candidate/exam')}>Begin examination</Button>
          )}
        </GlassPanel>
      </div>
    )
  }
  if (paper.isLoading) return <LoadingState title="Loading your paper" detail="From the centre examination server" />
  if (!paper.data) return <ErrorState title="Paper unavailable" message="No paper returned" onRetry={() => void paper.refetch()} />
  if (stage === 'complete' || paper.data.submitted_at) return <Complete view={paper.data} />
  return <ExamConsole view={paper.data} sid={sid!} confirmSubmit={stage === 'submit'} />
}

interface Receipt {
  submission_id: string
  manifest_sha256: string
  centre_id: string
  centre_key_id: string
  submitted_at: string
  answered: number
  finalized_reason: 'candidate' | 'deadline'
}

function Complete({ view }: { view: PaperView }) {
  const navigate = useNavigate()
  const sid = useAegisStore((s) => s.session?.sessionId)
  const answered = view.questions.filter((q) => q.answered).length
  const receipt = useQuery({
    queryKey: ['live', 'receipt', sid],
    queryFn: () => localFetch<{ receipt: Receipt }>(`/local/v1/sessions/${sid}/receipt`),
    enabled: Boolean(sid) && Boolean(view.submitted_at),
    retry: 2,
  })
  return (
    <div className="mx-auto max-w-xl p-6">
      <GlassPanel>
        <CheckCircle2 className="h-8 w-8 text-[#FFD60A]" />
        <SectionTitle>Submission recorded</SectionTitle>
        <p className="text-sm text-[#E3E5E8]">
          {view.submitted_at ? `Submitted at ${view.submitted_at} (centre server time).` : 'Submitted.'} {answered} of {view.questions.length} questions answered.
        </p>
        {receipt.data ? (
          <div className="mt-3 space-y-1 text-xs text-[#A1A1AA]" data-testid="candidate-receipt">
            <div>Receipt <span className="font-mono-tech text-white">{receipt.data.receipt.submission_id}</span>{receipt.data.receipt.finalized_reason === 'deadline' ? ' · closed at the deadline' : ''}</div>
            <div className="break-all">Manifest SHA-256 <span className="font-mono-tech text-white">{receipt.data.receipt.manifest_sha256}</span></div>
            <div>Signed by centre {receipt.data.receipt.centre_id} (key {receipt.data.receipt.centre_key_id}). Answers recorded: {receipt.data.receipt.answered}.</div>
          </div>
        ) : receipt.error ? (
          <p className="mt-3 text-xs text-[#FFD60A]">Receipt not available yet: {describeError(receipt.error)}</p>
        ) : null}
        <Button className="mt-4" variant="secondary" onClick={() => { useAegisStore.getState().setSession(null); navigate('/login', { replace: true }) }}>
          Finish
        </Button>
      </GlassPanel>
    </div>
  )
}

function ExamConsole({ view, sid, confirmSubmit }: { view: PaperView; sid: string; confirmSubmit: boolean }) {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const pushToast = useAegisStore((s) => s.pushToast)
  const [idx, setIdx] = useState(0)
  // Answers the server has, overlaid with changes this terminal saved locally but not yet on the server.
  const [restored] = useState<PendingAnswer[]>(() => loadPending(sid))
  const [answers, setAnswers] = useState<Record<string, string | null>>(() => ({
    ...Object.fromEntries(view.questions.map((q) => [q.question_id, q.selected_display_label])),
    ...Object.fromEntries(restored.map((p) => [p.question_id, p.display_label])),
  }))
  const [marked, setMarked] = useState<Set<string>>(() => {
    try {
      return new Set(JSON.parse(sessionStorage.getItem(`marks:${sid}`) ?? '[]') as string[])
    } catch {
      return new Set()
    }
  })
  const queue = useRef<PendingAnswer[]>(restored)
  const seqRef = useRef(Math.max(0, ...restored.map((p) => p.seq)))
  const [pending, setPending] = useState(restored.length)
  const [linkOk, setLinkOk] = useState(true)
  const [lastContact, setLastContact] = useState<number | null>(null)
  const [superseded, setSuperseded] = useState(false) // signed in on another terminal: this one is invalid
  const [closed, setClosed] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const flushing = useRef(false)

  // server-anchored countdown (offset corrects for the terminal's clock)
  const [offset] = useState(() => Date.parse(view.server_time) - Date.now())
  const deadline = view.deadline_at ? Date.parse(view.deadline_at) : null
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(t)
  }, [])
  const remaining = deadline ? Math.max(0, Math.floor((deadline - (now + offset)) / 1000)) : null

  const supersededRef = useRef(false) // once superseded, this terminal never sends again (no retry storm of 401s)
  const flush = useCallback(async () => {
    if (flushing.current || supersededRef.current) return
    flushing.current = true
    try {
      while (queue.current.length) {
        const item = queue.current[0]!
        try {
          await localFetch(`/local/v1/sessions/${sid}/responses`, { method: 'PUT', body: item, timeoutMs: 8000 })
          queue.current.shift()
          setLinkOk(true)
          setLastContact(Date.now())
        } catch (e) {
          const st = (e as { status?: number }).status
          if (st === 409 && (e as { backendCode?: string }).backendCode === 'stale_update') {
            queue.current.shift() // a newer change for this terminal was already saved
            continue
          }
          if (st === 401) {
            // The candidate signed in on another terminal: this terminal's session secret was replaced.
            supersededRef.current = true
            setSuperseded(true)
            break
          }
          if (st === 409) {
            setClosed(true)
            queue.current = []
            pushToast({ title: 'Responses closed', description: describeError(e), tone: 'warning' })
          } else {
            setLinkOk(false)
          }
          break
        } finally {
          setPending(queue.current.length)
          savePending(sid, queue.current)
        }
      }
    } finally {
      flushing.current = false
    }
  }, [sid, pushToast])

  useEffect(() => {
    if (superseded) return
    const t = window.setInterval(() => void flush(), 3000)
    return () => window.clearInterval(t)
  }, [flush, superseded])

  // Heartbeat: is the centre server reachable from this terminal right now?
  useEffect(() => {
    let stop = false
    const beat = async () => {
      try {
        await localFetch('/local/v1/status', { timeoutMs: 4000 })
        if (!stop) {
          setLinkOk(true)
          setLastContact(Date.now())
        }
      } catch {
        if (!stop) setLinkOk(false)
      }
    }
    void beat()
    const t = window.setInterval(() => void beat(), 5000)
    return () => {
      stop = true
      window.clearInterval(t)
    }
  }, [])

  useEffect(() => {
    sessionStorage.setItem(`marks:${sid}`, JSON.stringify([...marked]))
  }, [marked, sid])

  function choose(qid: string, label: string | null) {
    if (closed || superseded || remaining === 0) return
    setAnswers((a) => ({ ...a, [qid]: label }))
    // strictly increasing per change (server rejects an older retry arriving after a newer save)
    seqRef.current = Math.max(seqRef.current + 1, Date.now() * 1000)
    queue.current = [...queue.current.filter((x) => x.question_id !== qid), { question_id: qid, display_label: label, seq: seqRef.current }]
    savePending(sid, queue.current) // survives a reload or crash of this terminal
    setPending(queue.current.length)
    void flush()
  }

  async function submit() {
    if (submitting) return
    setSubmitting(true)
    try {
      await flush()
      if (queue.current.length) throw new Error(`${queue.current.length} answer(s) not yet saved on the centre server; try again when the connection returns`)
      await localFetch(`/local/v1/sessions/${sid}/submit`, { method: 'POST' })
      savePending(sid, [])
      await qc.invalidateQueries({ queryKey: ['live', 'paper', sid] })
      navigate('/candidate/complete')
    } catch (e) {
      pushToast({ title: 'Submission not completed', description: describeError(e), tone: 'critical' })
    } finally {
      setSubmitting(false)
    }
  }

  const q = view.questions[idx]!
  const answeredCount = Object.values(answers).filter(Boolean).length
  return (
    <div className="grid gap-5 p-4 lg:grid-cols-[1fr_300px]">
      {superseded ? (
        <div role="alert" data-testid="terminal-superseded" className="lg:col-span-2 rounded-[10px] border-2 border-[#FF8A80] bg-[#FF8A80]/10 p-3 text-sm text-white">
          <strong>This terminal is no longer valid.</strong> You signed in on another terminal, so this one cannot save answers.
          Continue on the new terminal: every answer already saved on the centre server is there.
        </div>
      ) : !linkOk ? (
        <div role="alert" data-testid="connection-lost" className="lg:col-span-2 rounded-[10px] border-2 border-[#FFD60A] bg-[#FFD60A]/10 p-3 text-sm text-white">
          <strong>Connection to the centre server lost.</strong> {pending} answer(s) are kept on this terminal and will be
          saved automatically when the connection returns (retrying every 3 s).
          {lastContact ? ` Last contact ${Math.max(0, Math.round((now - lastContact) / 1000))} s ago.` : ''} The timer keeps
          running on the centre server: answers that have not reached it by the deadline are not accepted.
        </div>
      ) : null}
      <GlassPanel>
        <div className="mb-3 flex items-center justify-between text-xs text-[#A1A1AA]">
          <span className="font-mono-tech">Question {idx + 1} / {view.questions.length}</span>
          <Button size="xs" variant={marked.has(q.question_id) ? 'primary' : 'ghost'}
            onClick={() => setMarked((m) => { const n = new Set(m); if (n.has(q.question_id)) n.delete(q.question_id); else n.add(q.question_id); return n })}>
            <Bookmark className="h-3 w-3" /> {marked.has(q.question_id) ? 'Marked for review' : 'Mark for review'}
          </Button>
        </div>
        <p className="whitespace-pre-wrap text-base text-white">{q.stem}</p>
        <div className="mt-4 space-y-2" role="radiogroup" aria-label={`Options for question ${idx + 1}`}>
          {q.options.map((o) => (
            <button key={o.display_label} type="button" role="radio" aria-checked={answers[q.question_id] === o.display_label}
              disabled={closed || remaining === 0}
              onClick={() => choose(q.question_id, o.display_label)}
              className={`flex w-full items-start gap-3 rounded-[10px] border p-3 text-left text-sm ${answers[q.question_id] === o.display_label ? 'border-[#FFD60A] bg-[#FFD60A]/10' : 'border-white/20 hover:bg-white/5'}`}>
              <span className="font-mono-tech text-[#FFD60A]">{o.display_label}</span>
              <span>{o.text}</span>
            </button>
          ))}
        </div>
        <div className="mt-4 flex justify-between">
          <Button size="sm" variant="secondary" disabled={idx === 0} onClick={() => setIdx(idx - 1)}><ChevronLeft className="h-3.5 w-3.5" /> Previous</Button>
          <Button size="sm" variant="ghost" disabled={!answers[q.question_id] || closed} onClick={() => choose(q.question_id, null)}>Clear answer</Button>
          <Button size="sm" variant="secondary" disabled={idx === view.questions.length - 1} onClick={() => setIdx(idx + 1)}>Next <ChevronRight className="h-3.5 w-3.5" /></Button>
        </div>
      </GlassPanel>
      <div className="space-y-4">
        <GlassPanel>
          <div className="flex items-center gap-2 text-xs text-[#A1A1AA]"><Clock className="h-3.5 w-3.5" /> Time remaining (centre server)</div>
          <DotMatrixNumber value={remaining === null ? '--:--' : formatDurationSeconds(remaining)} size="md" tone={remaining !== null && remaining < 300 ? 'yellow' : 'white'} />
          <div className="mt-3 flex items-center gap-2 text-xs">
            {linkOk ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
            <span data-testid="save-status">
              {linkOk ? (pending ? `saving ${pending}…` : 'all answers saved on centre server') : `centre server unreachable — ${pending} answer(s) waiting to save`}
            </span>
          </div>
          {closed && <p className="mt-2 text-xs text-white">Responses are closed.</p>}
        </GlassPanel>
        <GlassPanel>
          <div className="mb-2 flex flex-wrap gap-1.5 text-xs">
            <Tag ok>{answeredCount} answered</Tag>
            <Tag>{view.questions.length - answeredCount} unanswered</Tag>
            <Tag warn>{marked.size} marked</Tag>
          </div>
          <div className="grid grid-cols-8 gap-1">
            {view.questions.map((x, i) => (
              <button key={x.question_id} type="button" onClick={() => setIdx(i)} aria-label={`Go to question ${i + 1}`}
                className={`h-7 font-mono-tech text-[10px] ${i === idx ? 'outline outline-1 outline-white' : ''} ${answers[x.question_id] ? 'bg-[#FFD60A] text-black' : 'bg-white/10'} ${marked.has(x.question_id) ? 'ring-1 ring-[#FFD60A]' : ''}`}>
                {i + 1}
              </button>
            ))}
          </div>
          <Button className="mt-4 w-full" variant="primary" onClick={() => navigate('/candidate/submit')}>
            <Send className="h-3.5 w-3.5" /> Submit examination
          </Button>
        </GlassPanel>
      </div>
      <ConfirmationDialog
        open={confirmSubmit}
        onClose={() => navigate('/candidate/exam')}
        title="Submit examination?"
        description={`${answeredCount} of ${view.questions.length} answered, ${marked.size} marked for review. After submitting you cannot change any answer.`}
        confirmLabel="Submit"
        loading={submitting}
        onConfirm={submit}
      />
    </div>
  )
}
