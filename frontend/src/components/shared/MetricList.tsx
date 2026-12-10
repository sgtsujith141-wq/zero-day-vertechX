import { DotMatrixNumber, type DotMatrixTone } from '@/components/shared/DotMatrixNumber'

export interface MetricListItem {
  label: string
  sublabel?: string
  value: string | number
  suffix?: string
  tone?: DotMatrixTone
}

export function MetricList({ items }: { items: MetricListItem[] }) {
  return (
    <div className="divide-y divide-white/15">
      {items.map((item) => (
        <div key={item.label} className="flex items-center justify-between gap-4 py-3.5 first:pt-1 last:pb-1">
          <div className="min-w-0">
            <p className="text-sm font-medium text-white">{item.label}</p>
            {item.sublabel && (
              <p className="mt-0.5 truncate text-xs text-[#A1A1AA]">{item.sublabel}</p>
            )}
          </div>
          <div className="flex shrink-0 items-baseline gap-1.5">
            <DotMatrixNumber value={item.value} size="lg" tone={item.tone ?? 'white'} />
            {item.suffix && (
              <span className="font-mono-tech text-xs text-[#A1A1AA]">{item.suffix}</span>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
