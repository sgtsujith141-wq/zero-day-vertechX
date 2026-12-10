import { cn } from '@/lib/cn'

export type StatusTone = 'success' | 'warning' | 'critical' | 'intel' | 'accent' | 'neutral'

const dotColors: Record<StatusTone, string> = {
  success: 'bg-[#FFD60A]',
  warning: 'bg-white',
  critical: 'bg-white ring-1 ring-[#FFD60A]',
  intel: 'bg-[#E3E5E8]',
  accent: 'bg-[#FFD60A]',
  neutral: 'bg-[#66666C]',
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
      {label && <span className="text-[#E3E5E8]">{label}</span>}
    </span>
  )
}
