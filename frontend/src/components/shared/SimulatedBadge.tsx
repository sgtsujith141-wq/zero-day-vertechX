import { FlaskConical, ShieldAlert } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'

export function SimulatedBadge({ label = 'Simulated (Dev Mode)' }: { label?: string }) {
  return (
    <Badge
      tone="neutral"
      mono
      title="Development-mode synthetic capability — not backed by hardware or production server enforcement"
    >
      <FlaskConical className="h-3 w-3" />
      <span>{label}</span>
    </Badge>
  )
}

export function EnforcementNotice({
  title,
  description,
}: {
  title: string
  description: string
}) {
  return (
    <div className="flex items-start gap-2.5 rounded-[12px] border border-white/25 bg-[#080809] px-4 py-3 text-xs">
      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#FFD60A]" />
      <div>
        <span className="font-mono-tech font-semibold uppercase tracking-wider text-[#FFD60A]">
          {title}:{' '}
        </span>
        <span className="text-[#E3E5E8]">{description}</span>
      </div>
    </div>
  )
}
