import { forwardRef, type ButtonHTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost' | 'danger' | 'intel'
export type ButtonSize = 'xs' | 'sm' | 'md' | 'lg'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
}

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    'bg-[#FFD60A] text-[#0B0B0C] hover:bg-[#FFE23D] active:bg-[#DDB800] font-bold border border-[#FFD60A]',
  intel:
    'bg-transparent text-[#FFD60A] hover:bg-[#FFD60A]/10 font-semibold border border-[#FFD60A]',
  secondary:
    'bg-[#080809] text-white hover:bg-[#171719] border border-white/30 font-medium',
  outline:
    'bg-transparent text-white hover:bg-[#171719] border border-white/30 font-medium',
  ghost:
    'bg-transparent text-[#A1A1AA] hover:text-white hover:bg-[#171719] border border-transparent',
  danger:
    'bg-[#101011] text-white hover:bg-[#171719] border border-white/50 font-semibold',
}

const sizeClasses: Record<ButtonSize, string> = {
  xs: 'h-8 px-3 text-xs gap-1.5 rounded-[8px]',
  sm: 'h-9 px-3.5 text-xs gap-1.5 rounded-[10px]',
  md: 'h-11 px-4 text-sm gap-2 rounded-[10px]',
  lg: 'h-11 px-5 text-sm gap-2 rounded-[10px]',
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'secondary', size = 'md', loading, disabled, children, ...props }, ref) => {
    return (
      <button
        ref={ref}
        disabled={disabled || loading}
        className={cn(
          'inline-flex items-center justify-center whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FFD60A] focus-visible:ring-offset-1 focus-visible:ring-offset-black disabled:pointer-events-none disabled:opacity-50 cursor-pointer',
          variantClasses[variant],
          sizeClasses[size],
          className
        )}
        {...props}
      >
        {loading && (
          <span
            aria-hidden="true"
            className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
          />
        )}
        {children}
      </button>
    )
  }
)
Button.displayName = 'Button'
