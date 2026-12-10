import { Server, Wifi, WifiOff } from 'lucide-react'
import { StatusTag } from '@/components/shared/StatusTag'

export function ConnectionIndicator({
  label,
  status,
  detail,
}: {
  label: string
  status: 'online' | 'offline' | 'simulated' | 'unavailable'
  detail?: string
}) {
  const Icon = status === 'offline' || status === 'unavailable' ? WifiOff : status === 'online' ? Wifi : Server
  const tone =
    status === 'online' ? 'active' : status === 'simulated' ? 'outline' : 'danger'
  return (
    <div className="inline-flex items-center gap-2 rounded-[8px] border border-white/20 bg-[#080809] px-2.5 py-1 text-xs">
      <Icon className="h-3.5 w-3.5 text-[#FFD60A]" />
      <span className="text-[#E3E5E8]">{label}</span>
      <StatusTag tone={tone}>{status.toUpperCase()}</StatusTag>
      {detail && <span className="font-mono-tech text-[11px] text-[#A1A1AA]">{detail}</span>}
    </div>
  )
}
