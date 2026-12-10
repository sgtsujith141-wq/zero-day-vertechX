import { useEffect, useState } from 'react'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'

/**
 * Informational release countdown display.
 * Never unlocks release on the client; invokes onReachedZero callback so the
 * authoritative backend readiness endpoint is refreshed when T-0 arrives.
 */
export function ReleaseCountdown({
  scheduledReleaseAt,
  released,
  onReachedZero,
}: {
  scheduledReleaseAt: string
  released?: boolean
  onReachedZero?: () => void
}) {
  const [nowMs, setNowMs] = useState(() => Date.now())

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [])

  const targetMs = new Date(scheduledReleaseAt).getTime()
  const diffSec = Math.max(0, Math.floor((targetMs - nowMs) / 1000))

  useEffect(() => {
    if (diffSec === 0 && !released && onReachedZero) {
      onReachedZero()
    }
  }, [diffSec, released, onReachedZero])

  const mins = Math.floor(diffSec / 60)
  const secs = diffSec % 60
  const formatted = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`

  return (
    <div className="flex flex-wrap items-baseline gap-4">
      <DotMatrixNumber value={released ? '00:00' : formatted} size="hero" tone="yellow" />
      <span className="font-mono-tech text-xs uppercase tracking-[0.12em] text-[#E3E5E8]">
        {released
          ? 'RELEASE AUTHORIZED'
          : diffSec === 0
            ? 'WINDOW OPEN · AWAITING QUORUM / SERVER'
            : 'MINUTES UNTIL RELEASE'}
      </span>
    </div>
  )
}
