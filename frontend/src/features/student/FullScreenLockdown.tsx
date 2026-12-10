import { HelpCircle, Lock, ShieldAlert } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'

export function FullScreenLockdown({
  sessionRef,
  answeredCount = 0,
  incidentId,
  reason,
  onRequestAssistance,
  onSignOut,
}: {
  sessionRef: string
  answeredCount?: number
  incidentId?: string
  reason?: string
  onRequestAssistance: () => void
  onSignOut: () => void
}) {
  return (
    <div
      data-testid="ghostkill-lockdown"
      className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#0C0C0D] p-6 text-[#F3F3F4]"
    >
      <div className="w-full max-w-xl rounded-[10px] border border-[#E9AA52]/40 bg-[#111113] p-6 shadow-2xl space-y-5">
        <div className="flex items-start justify-between gap-4 border-b border-[#242427] pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-[8px] border border-[#E9AA52]/40 bg-[#E9AA52]/12 text-[#E9AA52]">
              <Lock className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold">
                Confidential Access Paused for Security Review
              </h1>
              <p className="font-mono-tech text-xs text-[#A1A1AA]">
                GhostKill Containment · Ref {sessionRef}
              </p>
            </div>
          </div>
          <Badge tone="warning">CONTAINED</Badge>
        </div>

        <div className="grid gap-2.5 sm:grid-cols-2 text-xs">
          <div className="rounded-[6px] border border-[#242427] bg-[#171719] p-3">
            <span className="text-[#8B8B94]">Protected Content</span>
            <p className="mt-1 font-semibold text-[#F3F3F4]">Concealed During Review</p>
          </div>
          <div className="rounded-[6px] border border-[#242427] bg-[#171719] p-3">
            <span className="text-[#8B8B94]">Operation Queue State</span>
            <p className="mt-1 font-mono-tech font-semibold text-[#4CAF80]">
              {answeredCount} Operation(s) Preserved
            </p>
          </div>
          <div className="rounded-[6px] border border-[#242427] bg-[#171719] p-3">
            <span className="text-[#8B8B94]">Incident Reference</span>
            <p className="mt-1 font-mono-tech font-semibold text-[#FF6B2B]">
              {incidentId ?? 'INC-PENDING'}
            </p>
          </div>
          <div className="rounded-[6px] border border-[#242427] bg-[#171719] p-3">
            <span className="text-[#8B8B94]">Authorization Status</span>
            <p className="mt-1 font-semibold text-[#E9AA52]">Awaiting Authorized Recovery</p>
          </div>
        </div>

        {reason && (
          <div className="rounded-[6px] border border-[#242427] bg-[#171719] p-3 text-xs">
            <span className="text-[#8B8B94]">Recorded Reason: </span>
            <span className="text-[#F3F3F4]">{reason}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#242427] pt-4 text-xs">
          <span className="inline-flex items-center gap-1.5 text-[#8B8B94]">
            <ShieldAlert className="h-4 w-4 text-[#E9AA52]" />
            Requires trusted backend recovery authorization.
          </span>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" onClick={onRequestAssistance}>
              <HelpCircle className="h-3.5 w-3.5" />
              Close Containment View
            </Button>
            <Button size="sm" variant="ghost" onClick={onSignOut} aria-label="Dismiss containment">
              Dismiss
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
