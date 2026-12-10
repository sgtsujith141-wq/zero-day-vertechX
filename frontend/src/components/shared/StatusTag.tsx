import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export type StatusTagTone = 'active' | 'outline' | 'muted' | 'danger'

const toneClasses: Record<StatusTagTone, string> = {
  active: 'bg-[#FFD60A] text-[#0B0B0C] border-[#FFD60A] font-semibold',
  outline: 'bg-transparent text-[#FFD60A] border-[#FFD60A] font-medium',
  muted: 'bg-transparent text-[#A1A1AA] border-white/30 font-medium',
  danger: 'bg-white/15 text-white border-white font-semibold',
}

export function StatusTag({
  tone = 'outline',
  className,
  children,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: StatusTagTone }) {
  return (
    <span
      className={cn(
        'font-mono-tech inline-flex items-center gap-1 rounded-none border px-2 py-0.5 text-[11px] uppercase leading-4 tracking-[0.08em]',
        toneClasses[tone],
        className
      )}
      {...props}
    >
      {children}
    </span>
  )
}
