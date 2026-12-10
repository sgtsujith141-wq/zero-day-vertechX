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
    'bg-[#2DD4BF] text-[#080D14] hover:bg-[#25BCA9] font-semibold border border-[#2DD4BF]/80 shadow-xs',
  intel:
    'bg-[#38BDF8] text-[#080D14] hover:bg-[#22ACE8] font-semibold border border-[#38BDF8]/80 shadow-xs',
  secondary:
    'bg-[var(--aegis-bg-elevated)] text-[var(--aegis-text-primary)] hover:bg-[#223044] border border-[var(--aegis-border)]',
  outline:
    'bg-transparent text-[var(--aegis-text-primary)] hover:bg-[var(--aegis-bg-elevated)] border border-[var(--aegis-border)]',
  ghost:
    'bg-transparent text-[var(--aegis-text-secondary)] hover:text-[var(--aegis-text-primary)] hover:bg-[var(--aegis-bg-elevated)] border border-transparent',
  danger:
    'bg-[#EF4444]/15 text-[#F87171] hover:bg-[#EF4444]/25 border border-[#EF4444]/40',
}

const sizeClasses: Record<ButtonSize, string> = {
  xs: 'h-7 px-2.5 text-xs gap-1.5 rounded-[5px]',
  sm: 'h-8 px-3 text-xs gap-1.5 rounded-[6px]',
  md: 'h-9 px-3.5 text-sm gap-2 rounded-[6px]',
  lg: 'h-10 px-4 text-sm gap-2 rounded-[8px]',
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'secondary', size = 'md', loading, disabled, children, ...props }, ref) => {
    return (
      <button
        ref={ref}
        disabled={disabled || loading}
        className={cn(
          'inline-flex items-center justify-center whitespace-nowrap font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2DD4BF]/60 focus-visible:ring-offset-1 focus-visible:ring-offset-[var(--aegis-bg-app)] disabled:pointer-events-none disabled:opacity-50 cursor-pointer',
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
