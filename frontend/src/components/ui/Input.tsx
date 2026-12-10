import { forwardRef, type InputHTMLAttributes, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(
        'h-9 w-full rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 text-sm text-[var(--aegis-text-primary)] placeholder:text-[var(--aegis-text-muted)] focus:border-[#FF6B2B] focus:outline-none focus:ring-1 focus:ring-[#FF6B2B]/50 disabled:cursor-not-allowed disabled:opacity-50',
        className
      )}
      {...props}
    />
  )
)
Input.displayName = 'Input'

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, children, ...props }, ref) => (
    <select
      ref={ref}
      className={cn(
        'h-9 w-full rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 text-sm text-[var(--aegis-text-primary)] focus:border-[#FF6B2B] focus:outline-none focus:ring-1 focus:ring-[#FF6B2B]/50 disabled:cursor-not-allowed disabled:opacity-50',
        className
      )}
      {...props}
    >
      {children}
    </select>
  )
)
Select.displayName = 'Select'

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => (
    <textarea
      ref={ref}
      className={cn(
        'w-full rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2 text-sm text-[var(--aegis-text-primary)] placeholder:text-[var(--aegis-text-muted)] focus:border-[#FF6B2B] focus:outline-none focus:ring-1 focus:ring-[#FF6B2B]/50 disabled:cursor-not-allowed disabled:opacity-50',
        className
      )}
      {...props}
    />
  )
)
Textarea.displayName = 'Textarea'
