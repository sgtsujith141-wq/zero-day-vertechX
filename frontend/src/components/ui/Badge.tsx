import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export type BadgeTone = 'neutral' | 'accent' | 'intel' | 'success' | 'warning' | 'critical'

const toneClasses: Record<BadgeTone, string> = {
  neutral: 'bg-transparent text-[#A1A1AA] border-white/30',
  accent: 'bg-[#FFD60A] text-[#0B0B0C] border-[#FFD60A] font-semibold',
  intel: 'bg-transparent text-[#FFD60A] border-[#FFD60A]/70',
  success: 'bg-transparent text-[#FFD60A] border-[#FFD60A]',
  warning: 'bg-[#101011] text-white border-[#FFD60A] border-dashed',
  critical: 'bg-[#171719] text-white border-white font-semibold',
}

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone
  mono?: boolean
}

export function Badge({ className, tone = 'neutral', mono = true, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-none border px-2 py-0.5 text-[11px] uppercase leading-4 tracking-[0.06em]',
        mono && 'font-mono-tech',
        toneClasses[tone],
        className
      )}
      {...props}
    />
  )
}
