import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'

export interface LifecycleStageItem {
  number: string
  name: string
  description: string
  meta: string
  state: 'completed' | 'current' | 'pending' | 'failed'
}

export function LifecycleStrip({ stages }: { stages: LifecycleStageItem[] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5 xl:grid-cols-10">
      {stages.map((st) => {
        const lineClass =
          st.state === 'completed'
            ? 'border-t-[3px] border-solid border-[#FFD60A]'
            : st.state === 'current'
              ? 'border-t-[3px] border-dashed border-[#FFD60A]'
              : st.state === 'failed'
                ? 'border-t-[3px] border-dotted border-white'
                : 'border-t-[3px] border-solid border-white/25'

        return (
          <div key={st.number} className={`${lineClass} pt-3 space-y-1`}>
            <DotMatrixNumber
              value={st.number}
              size="sm"
              tone={st.state === 'completed' || st.state === 'current' ? 'yellow' : 'muted'}
            />
            <p className="text-sm font-semibold text-white">{st.name}</p>
            <p className="text-xs leading-snug text-[#A1A1AA]">{st.description}</p>
            <p
              className={`font-mono-tech text-[11px] ${
                st.state === 'current'
                  ? 'text-[#FFD60A]'
                  : st.state === 'failed'
                    ? 'text-white underline'
                    : 'text-[#A1A1AA]'
              }`}
            >
              {st.meta}
            </p>
          </div>
        )
      })}
    </div>
  )
}
