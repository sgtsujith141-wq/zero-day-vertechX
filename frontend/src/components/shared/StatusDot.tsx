import { cn } from '@/lib/cn'

export type StatusTone = 'success' | 'warning' | 'critical' | 'intel' | 'accent' | 'neutral'

const dotColors: Record<StatusTone, string> = {
  success: 'bg-[#22C55E]',
  warning: 'bg-[#F59E0B]',
  critical: 'bg-[#EF4444]',
  intel: 'bg-[#38BDF8]',
  accent: 'bg-[#2DD4BF]',
  neutral: 'bg-[#64748B]',
}

export function StatusDot({
  tone = 'neutral',
  label,
  pulse = false,
  className,
}: {
  tone?: StatusTone
  label?: string
  pulse?: boolean
  className?: string
}) {
  return (
    <span className={cn('inline-flex items-center gap-1.5 text-xs', className)}>
      <span className="relative flex h-2 w-2">
        {pulse && (
          <span
            className={cn(
              'absolute inline-flex h-full w-full animate-ping rounded-full opacity-60',
              dotColors[tone]
            )}
          />
        )}
        <span className={cn('relative inline-flex h-2 w-2 rounded-full', dotColors[tone])} />
      </span>
      {label && <span className="text-[var(--aegis-text-secondary)]">{label}</span>}
    </span>
  )
}
