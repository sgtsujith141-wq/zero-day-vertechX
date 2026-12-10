import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

export interface MetricTileProps {
  label: string
  value: string | number
  meta?: string
  target?: string
  tone?: 'default' | 'accent' | 'intel' | 'success' | 'warning' | 'critical'
  icon?: ReactNode
  className?: string
}

const toneIndicator: Record<NonNullable<MetricTileProps['tone']>, string> = {
  default: 'border-l-[var(--aegis-border)]',
  accent: 'border-l-[#FF6B2B]',
  intel: 'border-l-[#38BDF8]',
  success: 'border-l-[#22C55E]',
  warning: 'border-l-[#F59E0B]',
  critical: 'border-l-[#EF4444]',
}

export function MetricTile({
  label,
  value,
  meta,
  target,
  tone = 'default',
  icon,
  className,
}: MetricTileProps) {
  return (
    <div
      className={cn(
        'rounded-[6px] border border-[var(--aegis-border)] border-l-2 bg-[var(--aegis-bg-panel)] px-3.5 py-3',
        toneIndicator[tone],
        className
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--aegis-text-secondary)]">
          {label}
        </span>
        {icon && <span className="text-[var(--aegis-text-muted)]">{icon}</span>}
      </div>
      <div className="mt-1.5 flex items-baseline justify-between gap-2">
        <span className="font-mono-tech text-xl font-semibold text-[var(--aegis-text-primary)]">
          {value}
        </span>
        {target && (
          <span className="font-mono-tech text-[11px] text-[var(--aegis-text-muted)]">
            Target: {target}
          </span>
        )}
      </div>
      {meta && <p className="mt-1 text-[11px] text-[var(--aegis-text-secondary)]">{meta}</p>}
    </div>
  )
}
