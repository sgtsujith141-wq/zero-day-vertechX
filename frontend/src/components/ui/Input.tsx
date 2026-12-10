import { forwardRef, type InputHTMLAttributes, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { cn } from '@/lib/cn'

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(
        'h-10 w-full rounded-[8px] border border-white/25 bg-[#080809] px-3 text-sm text-white placeholder:text-[#66666C] focus:border-[#FFD60A] focus:outline-none focus:ring-1 focus:ring-[#FFD60A]/50 disabled:cursor-not-allowed disabled:opacity-50',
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
        'h-10 w-full rounded-[8px] border border-white/25 bg-[#080809] px-3 text-sm text-white focus:border-[#FFD60A] focus:outline-none focus:ring-1 focus:ring-[#FFD60A]/50 disabled:cursor-not-allowed disabled:opacity-50',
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
        'w-full rounded-[8px] border border-white/25 bg-[#080809] px-3 py-2 text-sm text-white placeholder:text-[#66666C] focus:border-[#FFD60A] focus:outline-none focus:ring-1 focus:ring-[#FFD60A]/50 disabled:cursor-not-allowed disabled:opacity-50',
        className
      )}
      {...props}
    />
  )
)
Textarea.displayName = 'Textarea'
