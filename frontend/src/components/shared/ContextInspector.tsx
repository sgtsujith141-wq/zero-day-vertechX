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
        'glass-panel w-full shrink-0 lg:w-[340px] xl:w-[360px] flex flex-col p-0 overflow-hidden',
        className
      )}
    >
      <div className="flex items-start justify-between gap-3 border-b border-white/15 px-5 py-4">
        <div className="min-w-0">
          <h3 className="font-condensed truncate text-base font-semibold text-white">{title}</h3>
          {subtitle && (
            <p className="font-mono-tech mt-0.5 truncate text-xs text-[#A1A1AA]">{subtitle}</p>
          )}
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close inspector"
            className="rounded-[6px] p-1 text-[#A1A1AA] hover:bg-white/10 hover:text-white cursor-pointer"
          >
            <PanelRightClose className="hidden h-4 w-4 lg:block" />
            <X className="h-4 w-4 lg:hidden" />
          </button>
        )}
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto p-5 text-[13px]">{children}</div>
      {footer && (
        <div className="border-t border-white/15 bg-[#080809] px-5 py-3.5">{footer}</div>
      )}
    </aside>
  )
}
