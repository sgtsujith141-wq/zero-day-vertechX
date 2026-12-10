import { HelpCircle, Lock, ShieldAlert } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import type { StudentExamSession } from '@/types/generated/contracts'

export function FullScreenLockdown({
  studentSession,
  incidentId,
  onRequestAssistance,
  onSignOut,
}: {
  studentSession: StudentExamSession
  incidentId?: string
  onRequestAssistance: () => void
  onSignOut: () => void
}) {
  const answeredCount = Object.keys(studentSession.answers).length

  return (
    <div
      data-testid="ghostkill-lockdown"
      className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#080D14] p-6 text-[#E8EDF3]"
    >
      <div className="w-full max-w-xl rounded-[10px] border border-[#F59E0B]/40 bg-[#141D28] p-6 shadow-2xl space-y-5">
        <div className="flex items-start justify-between gap-4 border-b border-[#253241] pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-[8px] border border-[#F59E0B]/40 bg-[#F59E0B]/12 text-[#F59E0B]">
              <Lock className="h-5 w-5" />
            </div>
            <div>
              <h1 className="font-display text-lg font-semibold">
                Examination Session Paused for Security Review
              </h1>
              <p className="font-mono-tech text-xs text-[#A3B3C6]">
                GhostKill Containment · Session {studentSession.sessionId}
              </p>
            </div>
          </div>
          <Badge tone="warning">SUSPENDED</Badge>
        </div>

        <div className="grid gap-2.5 sm:grid-cols-2 text-xs">
          <div className="rounded-[6px] border border-[#253241] bg-[#101720] p-3">
            <span className="text-[#8294A8]">Examination Content</span>
            <p className="mt-1 font-semibold text-[#E8EDF3]">Concealed During Review</p>
          </div>
          <div className="rounded-[6px] border border-[#253241] bg-[#101720] p-3">
            <span className="text-[#8294A8]">Saved Responses</span>
            <p className="mt-1 font-mono-tech font-semibold text-[#4ADE80]">
              {answeredCount} Preserved Safely
            </p>
          </div>
          <div className="rounded-[6px] border border-[#253241] bg-[#101720] p-3">
            <span className="text-[#8294A8]">Incident Reference</span>
            <p className="mt-1 font-mono-tech font-semibold text-[#38BDF8]">
              {incidentId ?? 'INC-PENDING'}
            </p>
          </div>
          <div className="rounded-[6px] border border-[#253241] bg-[#101720] p-3">
            <span className="text-[#8294A8]">Invigilator Status</span>
            <p className="mt-1 font-semibold text-[#FBBF24]">Notified · Awaiting Recovery Auth</p>
          </div>
        </div>

        {studentSession.suspensionReason && (
          <div className="rounded-[6px] border border-[#253241] bg-[#101720] p-3 text-xs">
            <span className="text-[#8294A8]">Recorded Reason: </span>
            <span className="text-[#E8EDF3]">{studentSession.suspensionReason}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#253241] pt-4 text-xs">
          <span className="inline-flex items-center gap-1.5 text-[#8294A8]">
            <ShieldAlert className="h-4 w-4 text-[#F59E0B]" />
            Candidates are never automatically disqualified.
          </span>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" onClick={onRequestAssistance}>
              <HelpCircle className="h-3.5 w-3.5" />
              Request Invigilator Assistance
            </Button>
            <Button size="sm" variant="ghost" onClick={onSignOut} aria-label="Sign out">
              Sign Out
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
