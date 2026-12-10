import type { TrusteeApprovalView } from '@/types/generated/contracts'

export function TrusteeProgress({
  approvals,
  quorumRequired,
}: {
  approvals: TrusteeApprovalView[]
  quorumRequired: number
}) {
  const approvedCount = approvals.filter((a) => a.decision === 'approve').length
  const total = approvals.length || 5
  const pct = Math.min(100, Math.round((approvedCount / Math.max(1, quorumRequired)) * 100))

  return (
    <div className="space-y-3">
      <div className="h-[4px] w-full bg-white/15">
        <div
          className="h-full bg-[#FFD60A] transition-all"
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-5 sm:gap-0 sm:divide-x sm:divide-white/15">
        {approvals.map((a) => {
          const isApproved = a.decision === 'approve'
          const isRejected = a.decision === 'reject'
          return (
            <div key={a.trusteeId} className="py-1 sm:px-2.5 sm:first:pl-0 sm:last:pr-0">
              <p className="truncate font-mono-tech text-xs text-white">
                K{a.trusteeId} · {a.trusteeName}
              </p>
              <p
                className={`mt-0.5 text-xs ${
                  isApproved
                    ? 'font-semibold text-[#FFD60A]'
                    : isRejected
                      ? 'font-semibold text-white underline decoration-dashed'
                      : 'text-[#A1A1AA]'
                }`}
              >
                {isApproved ? 'Approved' : isRejected ? 'Rejected' : `Waiting (${total - approvedCount > 0 ? 'pending' : '—'})`}
              </p>
            </div>
          )
        })}
      </div>
    </div>
  )
}
