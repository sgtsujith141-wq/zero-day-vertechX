import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export type BadgeTone = 'neutral' | 'accent' | 'intel' | 'success' | 'warning' | 'critical'

const toneClasses: Record<BadgeTone, string> = {
  neutral: 'bg-[var(--surface-elevated)] text-[var(--text-secondary)] border-[var(--border)]',
  accent: 'bg-[#FF6B2B]/12 text-[#FF6B2B] border-[#FF6B2B]/30',
  intel: 'bg-[#7A9CC6]/12 text-[#7A9CC6] border-[#7A9CC6]/30',
  success: 'bg-[#4CAF80]/12 text-[#4CAF80] border-[#4CAF80]/30',
  warning: 'bg-[#E9AA52]/12 text-[#E9AA52] border-[#E9AA52]/30',
  critical: 'bg-[#EF6262]/12 text-[#EF6262] border-[#EF6262]/30',
}

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone
  mono?: boolean
}

export function Badge({ className, tone = 'neutral', mono = false, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-[4px] border px-2 py-0.5 text-[11px] font-medium leading-4 tracking-wide',
        mono && 'font-mono-tech',
        toneClasses[tone],
        className
      )}
      {...props}
    />
  )
}
