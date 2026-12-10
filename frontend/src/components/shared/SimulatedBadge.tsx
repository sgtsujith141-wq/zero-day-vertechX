import { FlaskConical, ShieldAlert } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'

export function SimulatedBadge({ label = 'Simulated (Dev Mode)' }: { label?: string }) {
  return (
    <Badge tone="warning" mono title="Development-mode synthetic capability — not backed by hardware or production server enforcement">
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
    <div className="flex items-start gap-2.5 rounded-[6px] border border-[#F59E0B]/30 bg-[#F59E0B]/8 px-3.5 py-2.5 text-xs">
      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#F59E0B]" />
      <div>
        <span className="font-semibold text-[#FBBF24]">{title}: </span>
        <span className="text-[var(--aegis-text-secondary)]">{description}</span>
      </div>
    </div>
  )
}
