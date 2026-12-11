import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { LiveBadge, SectionTitle } from '@/features/live/kit'

/** Shown in live deployments for modules that have no backend implementation. Nothing is simulated. */
export function LiveUnavailable({ title, reason }: { title: string; reason: string }) {
  return (
    <div className="space-y-5">
      <PageHeader title={title} subtitle="Planned: not available in this deployment" badge={<LiveBadge label="Live · planned" />} />
      <GlassPanel>
        <SectionTitle>Planned (not implemented)</SectionTitle>
        <p className="text-sm text-[#E3E5E8]">{reason}</p>
        <p className="mt-2 text-xs text-[#A1A1AA]">The development build shows a design mock of this module; it is deliberately disabled here so no simulated result can be mistaken for a real one.</p>
      </GlassPanel>
    </div>
  )
}
