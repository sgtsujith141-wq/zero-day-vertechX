import { cn } from '@/lib/cn'

export interface TabItem {
  id: string
  label: string
  count?: number
}

export interface TabsProps {
  tabs: TabItem[]
  activeTab: string
  onChange: (id: string) => void
  className?: string
}

export function Tabs({ tabs, activeTab, onChange, className }: TabsProps) {
  return (
    <div
      role="tablist"
      className={cn(
        'inline-flex flex-wrap items-center gap-1 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-1',
        className
      )}
    >
      {tabs.map((tab) => {
        const active = tab.id === activeTab
        return (
          <button
            key={tab.id}
            role="tab"
            type="button"
            aria-selected={active}
            onClick={() => onChange(tab.id)}
            className={cn(
              'inline-flex items-center gap-1.5 rounded-[4px] px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer',
              active
                ? 'bg-[var(--aegis-bg-elevated)] text-[var(--aegis-text-primary)] shadow-xs'
                : 'text-[var(--aegis-text-secondary)] hover:text-[var(--aegis-text-primary)]'
            )}
          >
            <span>{tab.label}</span>
            {tab.count !== undefined && (
              <span className="font-mono-tech rounded bg-black/20 px-1.5 py-0.5 text-[10px]">
                {tab.count}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
