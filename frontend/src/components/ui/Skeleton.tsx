import { cn } from '@/lib/cn'

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        'animate-pulse rounded-[4px] bg-[var(--aegis-bg-elevated)]',
        className
      )}
    />
  )
}
