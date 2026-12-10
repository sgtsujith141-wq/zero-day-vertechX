import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export type BadgeTone = 'neutral' | 'accent' | 'intel' | 'success' | 'warning' | 'critical'

const toneClasses: Record<BadgeTone, string> = {
  neutral: 'bg-[var(--aegis-bg-elevated)] text-[var(--aegis-text-secondary)] border-[var(--aegis-border)]',
  accent: 'bg-[#2DD4BF]/12 text-[#2DD4BF] border-[#2DD4BF]/30',
  intel: 'bg-[#38BDF8]/12 text-[#38BDF8] border-[#38BDF8]/30',
  success: 'bg-[#22C55E]/12 text-[#4ADE80] border-[#22C55E]/30',
  warning: 'bg-[#F59E0B]/12 text-[#FBBF24] border-[#F59E0B]/30',
  critical: 'bg-[#EF4444]/12 text-[#F87171] border-[#EF4444]/30',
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
