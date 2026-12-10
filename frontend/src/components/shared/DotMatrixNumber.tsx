import { cn } from '@/lib/cn'

export type DotMatrixSize = 'hero' | 'lg' | 'md' | 'sm'
export type DotMatrixTone = 'yellow' | 'white' | 'muted'

const sizeMap: Record<DotMatrixSize, string> = {
  hero: 'text-5xl sm:text-7xl font-extrabold leading-none tracking-[0.04em]',
  lg: 'text-3xl sm:text-4xl font-extrabold leading-none tracking-[0.03em]',
  md: 'text-2xl font-bold leading-none tracking-[0.03em]',
  sm: 'text-base font-bold leading-none tracking-[0.03em]',
}

const toneMap: Record<DotMatrixTone, string> = {
  yellow: 'text-[#FFD60A]',
  white: 'text-white',
  muted: 'text-[#A1A1AA]',
}

export function DotMatrixNumber({
  value,
  size = 'md',
  tone = 'white',
  className,
}: {
  value: string | number
  size?: DotMatrixSize
  tone?: DotMatrixTone
  className?: string
}) {
  return (
    <span className={cn('font-doto inline-block', sizeMap[size], toneMap[tone], className)}>
      {value}
    </span>
  )
}
