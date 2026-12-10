import type { ReactNode } from 'react'
import { PanelRightClose, X } from 'lucide-react'
import { cn } from '@/lib/cn'

interface ContextInspectorProps {
  title: string
  subtitle?: string
  open: boolean
  onClose?: () => void
  children: ReactNode
  footer?: ReactNode
  className?: string
}

export function ContextInspector({
  title,
  subtitle,
  open,
  onClose,
  children,
  footer,
  className,
}: ContextInspectorProps) {
  if (!open) return null

  return (
    <aside
      aria-label={title}
      className={cn(
        'w-full shrink-0 rounded-[8px] border border-[var(--border)] bg-[var(--surface)] lg:w-[340px] xl:w-[360px]',
        'flex flex-col',
        className
      )}
    >
      <div className="flex items-start justify-between gap-3 border-b border-[var(--border-subtle)] px-4 py-3">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
          {subtitle && (
            <p className="mt-0.5 truncate text-xs text-[var(--text-muted)]">{subtitle}</p>
          )}
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close inspector"
            className="rounded-[4px] p-1 text-[var(--text-muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text-primary)]"
          >
            <PanelRightClose className="hidden h-4 w-4 lg:block" />
            <X className="h-4 w-4 lg:hidden" />
          </button>
        )}
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto p-4 text-[13px]">{children}</div>
      {footer && (
        <div className="border-t border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-3">
          {footer}
        </div>
      )}
    </aside>
  )
}
