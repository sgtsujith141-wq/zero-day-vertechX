import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode
  title: string
  description: string
  action?: ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-[8px] border border-dashed border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)]/50 px-6 py-10 text-center',
        className
      )}
    >
      {icon && (
        <div className="mb-3 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] p-2.5 text-[var(--aegis-text-secondary)]">
          {icon}
        </div>
      )}
      <h4 className="text-sm font-semibold text-[var(--aegis-text-primary)]">{title}</h4>
      <p className="mt-1 max-w-md text-xs text-[var(--aegis-text-secondary)]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
