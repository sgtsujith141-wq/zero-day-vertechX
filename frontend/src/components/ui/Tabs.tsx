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
        'flex flex-wrap items-center gap-6 border-b border-white/15',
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
              'inline-flex items-center gap-2 border-b-[3px] pb-2.5 text-sm font-medium transition-colors cursor-pointer -mb-px',
              active
                ? 'border-[#FFD60A] text-white'
                : 'border-transparent text-[#A1A1AA] hover:text-white'
            )}
          >
            <span>{tab.label}</span>
            {tab.count !== undefined && (
              <span className="font-mono-tech border border-white/25 px-1.5 py-0.5 text-[10px] text-[#FFD60A]">
                {tab.count}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
