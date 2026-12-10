import { AlertTriangle, CheckCircle2, Clock, HelpCircle, ShieldAlert } from 'lucide-react'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { StatusTag } from '@/components/shared/StatusTag'
import { formatTimestamp } from '@/lib/format'

export type VerificationStatus = 'verified' | 'unverified' | 'pending' | 'unavailable' | 'invalid' | 'tampered'

export interface VerificationItem {
  label: string
  status: VerificationStatus
  detail: string
  reference?: string
  checkedAt?: string
}

const STATUS_META: Record<VerificationStatus, { label: string; tone: 'active' | 'outline' | 'muted' | 'danger' }> = {
  verified: { label: 'VERIFIED', tone: 'active' },
  unverified: { label: 'UNVERIFIED', tone: 'outline' },
  pending: { label: 'PENDING', tone: 'outline' },
  unavailable: { label: 'UNAVAILABLE', tone: 'muted' },
  invalid: { label: 'INVALID', tone: 'danger' },
  tampered: { label: 'TAMPERED', tone: 'danger' },
}

export function VerificationPanel({
  title,
  subtitle,
  items,
}: {
  title: string
  subtitle?: string
  items: VerificationItem[]
}) {
  return (
    <GlassPanel className="space-y-3">
      <div>
        <h3 className="font-condensed text-base font-semibold uppercase tracking-[0.08em] text-white">
          {title}
        </h3>
        {subtitle && <p className="mt-0.5 text-xs text-[#A1A1AA]">{subtitle}</p>}
      </div>
      <div className="divide-y divide-white/10">
        {items.map((item) => {
          const meta = STATUS_META[item.status]
          const Icon =
            item.status === 'verified'
              ? CheckCircle2
              : item.status === 'tampered' || item.status === 'invalid'
                ? ShieldAlert
                : item.status === 'unavailable'
                  ? HelpCircle
                  : item.status === 'pending'
                    ? Clock
                    : AlertTriangle
          return (
            <div key={item.label} className="flex flex-wrap items-start justify-between gap-3 py-2.5 text-xs">
              <div className="flex items-start gap-2.5 min-w-0">
                <Icon
                  className={`mt-0.5 h-4 w-4 shrink-0 ${
                    item.status === 'verified' ? 'text-[#FFD60A]' : 'text-[#A1A1AA]'
                  }`}
                />
                <div className="min-w-0">
                  <p className="font-medium text-white">{item.label}</p>
                  <p className="mt-0.5 text-[#A1A1AA]">{item.detail}</p>
                  {item.reference && (
                    <p className="mt-1 truncate font-mono-tech text-[11px] text-[#E3E5E8]">{item.reference}</p>
                  )}
                </div>
              </div>
              <div className="flex flex-col items-end gap-1 shrink-0">
                <StatusTag tone={meta.tone}>{meta.label}</StatusTag>
                {item.checkedAt && (
                  <span className="font-mono-tech text-[10px] text-[#66666C]">
                    {formatTimestamp(item.checkedAt)}
                  </span>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </GlassPanel>
  )
}
