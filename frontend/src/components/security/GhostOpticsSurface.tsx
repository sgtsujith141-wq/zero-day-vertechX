import { useMemo, type ReactNode } from 'react'
import { GhostMarkOverlay } from '@/components/security/GhostMarkOverlay'
import { cn } from '@/lib/cn'

export type GhostOpticsMode = 'standard' | 'watermarked' | 'spatial' | 'privacy'

export interface GhostOpticsSurfaceProps {
  mode: GhostOpticsMode
  examId: string
  centreId: string
  paperId: string
  sessionId: string
  terminalId?: string
  pageOrQuestionRef: string
  restrictSelection?: boolean
  patternScale?: number
  lineDensity?: number
  watermarkOpacity?: number
  children: ReactNode
  className?: string
}

function deterministicSeedOffset(seed: string): number {
  let acc = 0
  for (let i = 0; i < seed.length; i += 1) {
    acc = (acc * 33 + seed.charCodeAt(i)) % 24
  }
  return acc
}

export function GhostOpticsSurface({
  mode,
  examId,
  centreId,
  paperId,
  sessionId,
  terminalId,
  pageOrQuestionRef,
  restrictSelection = false,
  patternScale = 1,
  lineDensity = 1,
  watermarkOpacity,
  children,
  className,
}: GhostOpticsSurfaceProps) {
  const safeId = sessionId.replace(/[^a-zA-Z0-9]/g, '')
  const phase = useMemo(
    () => deterministicSeedOffset(`${centreId}-${paperId}-${sessionId}`),
    [centreId, paperId, sessionId]
  )
  const tileSize = Math.round(72 * patternScale)
  const strokeW = Number((0.65 * lineDensity).toFixed(2))
  const resolvedWatermarkOpacity = watermarkOpacity ?? (mode === 'privacy' ? 0.1 : 0.065)
  const microtext = `AEGIS·OPTICS·${examId}·${centreId}·${paperId}·${sessionId}·${pageOrQuestionRef}·UNSIGNED-DEMO`

  return (
    <div
      data-ghostoptics-mode={mode}
      className={cn(
        'relative overflow-hidden rounded-[8px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)]',
        restrictSelection && 'select-none',
        className
      )}
    >
      {/* Procedural Guilloché & Geometric Grid Layer */}
      {(mode === 'spatial' || mode === 'privacy') && (
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full"
          style={{ opacity: mode === 'privacy' ? 0.085 : 0.06 }}
        >
          <defs>
            <pattern
              id={`guilloche-${safeId}-${mode}`}
              width={tileSize}
              height={tileSize}
              patternUnits="userSpaceOnUse"
              patternTransform={`translate(${phase}, ${Math.floor(phase / 2)}) scale(${patternScale})`}
            >
              {/* Orthogonal fine engineering grid */}
              <path d="M 36 0 L 36 72 M 0 36 L 72 36" fill="none" stroke="#38BDF8" strokeWidth={strokeW * 0.7} />
              {/* Intertwined guilloché sine waves */}
              <path
                d="M 0 18 Q 18 2 36 18 T 72 18 M 0 54 Q 18 38 36 54 T 72 54"
                fill="none"
                stroke="#FF6B2B"
                strokeWidth={strokeW}
              />
              <path
                d="M 0 18 Q 18 34 36 18 T 72 18 M 0 54 Q 18 70 36 54 T 72 54"
                fill="none"
                stroke="#38BDF8"
                strokeWidth={strokeW * 0.85}
              />
              {/* Concentric rosette guides */}
              <ellipse cx="36" cy="36" rx="16" ry="10" fill="none" stroke="#FF6B2B" strokeWidth="0.45" />
              <ellipse cx="36" cy="36" rx="10" ry="16" fill="none" stroke="#38BDF8" strokeWidth="0.45" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill={`url(#guilloche-${safeId}-${mode})`} />
        </svg>
      )}

      {/* Low-contrast diagonal security hatch for Privacy Mode */}
      {mode === 'privacy' && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-[0.055]"
          style={{
            backgroundImage:
              'repeating-linear-gradient(135deg, #FF6B2B 0px, #FF6B2B 1px, transparent 1px, transparent 12px)',
          }}
        />
      )}

      {/* Repeated distributed GhostMark watermarks */}
      {(mode === 'watermarked' || mode === 'spatial' || mode === 'privacy') && (
        <GhostMarkOverlay
          examId={examId}
          centreId={centreId}
          paperId={paperId}
          sessionId={sessionId}
          terminalId={terminalId}
          pageOrQuestionRef={pageOrQuestionRef}
          opacity={resolvedWatermarkOpacity}
        />
      )}

      {/* Microtext perimeter security ribbon */}
      {mode !== 'standard' && (
        <div
          aria-hidden="true"
          className="pointer-events-none relative z-10 truncate border-b border-[var(--aegis-border)]/70 bg-[var(--aegis-bg-secondary)]/60 px-3 py-0.5 font-mono-tech text-[9px] tracking-[0.14em] text-[var(--aegis-text-muted)]"
        >
          {microtext} · {microtext}
        </div>
      )}

      <div className="relative z-10">{children}</div>
    </div>
  )
}
