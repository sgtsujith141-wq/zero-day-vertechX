import { GlassPanel } from '@/components/shared/GlassPanel'
import { StatusTag } from '@/components/shared/StatusTag'
import { formatTimestamp } from '@/lib/format'

export interface TimelineEntry {
  id: string
  timestamp: string
  category: string
  summary: string
  provenance: string
  reference?: string
  verificationStatus?: 'verified' | 'unverified' | 'pending' | 'unavailable'
}

export function AuditTimeline({
  title,
  entries,
  emptyLabel = 'No timeline entries recorded yet.',
}: {
  title: string
  entries: TimelineEntry[]
  emptyLabel?: string
}) {
  return (
    <GlassPanel className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="font-condensed text-base font-semibold uppercase tracking-[0.08em] text-white">
          {title}
        </h3>
        <span className="font-mono-tech text-[11px] text-[#A1A1AA]">{entries.length} entries</span>
      </div>
      {entries.length === 0 ? (
        <p className="py-6 text-center text-xs text-[#A1A1AA]">{emptyLabel}</p>
      ) : (
        <div className="space-y-2">
          {entries.map((entry) => (
            <div
              key={entry.id}
              className="flex flex-wrap items-start justify-between gap-2 rounded-[10px] border border-white/15 bg-[#080809] px-3.5 py-2.5 text-xs"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono-tech text-[11px] text-[#FFD60A]">
                    {formatTimestamp(entry.timestamp)}
                  </span>
                  <StatusTag tone="outline">{entry.category}</StatusTag>
                  <span className="font-mono-tech text-[10px] text-[#A1A1AA]">{entry.provenance}</span>
                </div>
                <p className="text-[#E3E5E8]">{entry.summary}</p>
                {entry.reference && (
                  <p className="truncate font-mono-tech text-[11px] text-[#A1A1AA]">
                    Ref: {entry.reference}
                  </p>
                )}
              </div>
              {entry.verificationStatus && (
                <StatusTag tone={entry.verificationStatus === 'verified' ? 'active' : 'muted'}>
                  {entry.verificationStatus.toUpperCase()}
                </StatusTag>
              )}
            </div>
          ))}
        </div>
      )}
    </GlassPanel>
  )
}
