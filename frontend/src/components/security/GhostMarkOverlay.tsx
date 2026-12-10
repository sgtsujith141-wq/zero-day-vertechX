import { useMemo } from 'react'
import { getServices } from '@/services/factory'

export interface GhostMarkOverlayProps {
  examId: string
  centreId: string
  paperId: string
  sessionId: string
  terminalId?: string
  pageOrQuestionRef: string
  opacity?: number
}

export function GhostMarkOverlay({
  examId,
  centreId,
  paperId,
  sessionId,
  terminalId,
  pageOrQuestionRef,
  opacity = 0.08,
}: GhostMarkOverlayProps) {
  const payload = useMemo(
    () =>
      getServices().watermark.generatePayload({
        examId,
        centreId,
        paperId,
        sessionId,
        terminalId,
        pageOrQuestionRef,
      }),
    [examId, centreId, paperId, sessionId, terminalId, pageOrQuestionRef]
  )

  const label = `${payload.centreId} · ${payload.paperId} · ${payload.sessionId} · ${payload.token}`

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 overflow-hidden select-none"
      style={{ opacity }}
    >
      <div className="grid h-[140%] w-[140%] -translate-x-10 -translate-y-10 -rotate-24 grid-cols-3 gap-10">
        {Array.from({ length: 12 }).map((_, idx) => (
          <div
            key={idx}
            className="font-mono-tech flex items-center justify-center whitespace-nowrap text-[11px] font-medium tracking-widest text-[var(--aegis-text-primary)]"
          >
            {label}
          </div>
        ))}
      </div>
    </div>
  )
}
