import type { ReactNode } from 'react'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { StatusTag } from '@/components/shared/StatusTag'

export interface WorkspaceHeaderProps {
  title: string
  subtitle?: string
  examId?: string
  examState?: string
  badge?: ReactNode
  actions?: ReactNode
}

export function WorkspaceHeader({
  title,
  subtitle,
  examId,
  examState,
  badge,
  actions,
}: WorkspaceHeaderProps) {
  return (
    <div className="space-y-3">
      <PageHeader title={title} subtitle={subtitle} badge={badge} actions={actions} />
      {(examId || examState) && (
        <GlassPanel className="flex flex-wrap items-center justify-between gap-2 !px-4 !py-2.5 text-xs">
          <div className="flex items-center gap-3">
            {examId && (
              <span className="font-mono-tech text-white">
                EXAM: <strong className="text-[#FFD60A]">{examId}</strong>
              </span>
            )}
            {examState && <StatusTag tone="outline">{examState}</StatusTag>}
          </div>
        </GlassPanel>
      )}
    </div>
  )
}
