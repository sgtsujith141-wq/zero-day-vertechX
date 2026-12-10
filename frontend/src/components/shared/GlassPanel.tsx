import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export function GlassPanel({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('glass-panel p-5 sm:p-6', className)} {...props} />
}
