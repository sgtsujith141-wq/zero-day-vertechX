import { AlertTriangle, RefreshCw } from 'lucide-react'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'

export function ErrorState({
  title,
  message,
  statusCode,
  onRetry,
}: {
  title: string
  message: string
  statusCode?: number
  onRetry?: () => void
}) {
  return (
    <GlassPanel role="alert" className="space-y-3 border-white/40 bg-[#080809]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-[#FFD60A]" />
          <h4 className="text-sm font-semibold text-white">{title}</h4>
        </div>
        {statusCode && <StatusTag tone="danger">HTTP {statusCode}</StatusTag>}
      </div>
      <p className="text-xs text-[#E3E5E8]">{message}</p>
      {onRetry && (
        <div>
          <Button size="xs" variant="secondary" onClick={onRetry}>
            <RefreshCw className="h-3 w-3" />
            Refresh State
          </Button>
        </div>
      )}
    </GlassPanel>
  )
}
