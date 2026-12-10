import { Loader2 } from 'lucide-react'
import { GlassPanel } from '@/components/shared/GlassPanel'

export function LoadingState({
  title,
  detail,
  elapsedSeconds,
}: {
  title: string
  detail?: string
  elapsedSeconds?: number
}) {
  return (
    <GlassPanel
      role="status"
      aria-live="polite"
      className="flex flex-wrap items-center justify-between gap-3 border-[rgba(255,214,10,0.42)] !py-4"
    >
      <div className="flex items-center gap-3">
        <Loader2 className="h-4 w-4 animate-spin text-[#FFD60A]" aria-hidden="true" />
        <div>
          <p className="text-sm font-medium text-white">{title}</p>
          {detail && <p className="text-xs text-[#A1A1AA]">{detail}</p>}
        </div>
      </div>
      {typeof elapsedSeconds === 'number' && (
        <span className="font-mono-tech text-xs text-[#FFD60A]">
          ELAPSED {elapsedSeconds}s
        </span>
      )}
    </GlassPanel>
  )
}
