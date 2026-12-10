import type { ReactNode } from 'react'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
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

export function MetricTile({
  label,
  value,
  meta,
  target,
  tone = 'default',
  icon,
  className,
}: MetricTileProps) {
  const rawValue = String(value)
  const isNumericMetric =
    typeof value === 'number' || (/^[0-9.,:%/+\-\s≤≥<>=NA]+$/.test(rawValue) && rawValue.length <= 12)
  const valueToneClass = tone === 'accent' || tone === 'success' ? 'text-[#FFD60A]' : 'text-white'

  return (
    <div className={cn('glass-panel overflow-hidden px-5 py-4', className)}>
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono-tech text-[11px] font-medium uppercase tracking-[0.08em] text-[#A1A1AA]">
          {label}
        </span>
        {icon && <span className="text-[#A1A1AA]">{icon}</span>}
      </div>
      <div className="mt-2 min-w-0">
        {isNumericMetric ? (
          <DotMatrixNumber
            value={value}
            size="lg"
            tone={tone === 'accent' || tone === 'success' ? 'yellow' : 'white'}
          />
        ) : (
          <span
            className={cn('block truncate font-mono-tech text-lg font-semibold tracking-tight', valueToneClass)}
            title={rawValue}
          >
            {rawValue}
          </span>
        )}
      </div>
      {(meta || target) && (
        <div className="mt-2 flex items-center justify-between gap-2 text-xs text-[#A1A1AA]">
          {meta && <span className="truncate">{meta}</span>}
          {target && <span className="font-mono-tech shrink-0 text-[11px]">{target}</span>}
        </div>
      )}
    </div>
  )
}
