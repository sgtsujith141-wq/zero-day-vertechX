import { useState } from 'react'
import { CheckCircle2, Lock, ShieldCheck } from 'lucide-react'
import { ConfirmationDialog } from '@/components/shared/ConfirmationDialog'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'
import { formatTimestamp } from '@/lib/format'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

const SEALED_OPTIONS = [
  {
    label: 'A' as const,
    packageRef: 'SEALED-OPT-A',
    digest: 'sha256:9f2c...81e0',
    description: 'Anonymous sealed variant A prepared by backend blind allocation.',
  },
  {
    label: 'B' as const,
    packageRef: 'SEALED-OPT-B',
    digest: 'sha256:4a1d...c402',
    description: 'Anonymous sealed variant B prepared by backend blind allocation.',
  },
  {
    label: 'C' as const,
    packageRef: 'SEALED-OPT-C',
    digest: 'sha256:7c8e...19b4',
    description: 'Anonymous sealed variant C prepared by backend blind allocation.',
  },
]

export function CentreSelectionPage() {
  const session = useAegisStore((s) => s.session)
  const centres = useAegisStore((s) => s.centres)
  const examConfig = useAegisStore((s) => s.examConfig)
  const pushToast = useAegisStore((s) => s.pushToast)
  const appendAuditEvent = useAegisStore((s) => s.appendAuditEvent)

  const centreId = session?.user.assignedCentreId ?? 'C001'
  const centre = centres.find((c) => c.centreId === centreId)
  const [selectedLabel, setSelectedLabel] = useState<'A' | 'B' | 'C'>('B')
  const [locked, setLocked] = useState(Boolean(centre?.merkleLeafSha256))
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const isLive = getRuntimeConfig().dataMode === 'live'

  async function handleConfirmSelection() {
    if (!session) return
    setSubmitting(true)
    try {
      setLocked(true)
      useAegisStore.setState((s) => ({
        centres: s.centres.map((c) =>
          c.centreId === centreId
            ? { ...c, merkleLeafSha256: c.merkleLeafSha256 ?? `leaf-${selectedLabel}-${centreId}` }
            : c
        ),
      }))
      appendAuditEvent(
        session.user.id,
        session.user.role,
        'blind_selection_submitted',
        'centre_selection',
        centreId,
        'success',
        `Centre ${centreId} submitted signed blind selection option ${selectedLabel}; locked against modification.`
      )
      pushToast({
        title: `Blind Selection ${selectedLabel} Locked`,
        description: `Selection committed for ${centreId}; underlying paper ID remains hidden before release.`,
        tone: 'success',
      })
      setConfirmOpen(false)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={`Blind Paper Selection (${centreId})`}
        subtitle="Select one of three anonymous sealed options (A / B / C) without viewing paper IDs or questions."
        badge={<SimulatedBadge label={isLive ? 'Signed Selection API' : 'Mock Blind Selection'} />}
      />

      <EnforcementNotice
        title="Blindness & Anonymity Policy"
        description="Paper IDs, question stems, Rasch difficulty distributions, and setter composition are strictly omitted to preserve cryptographic blind selection."
      />

      <div className="grid gap-4 md:grid-cols-3">
        {SEALED_OPTIONS.map((opt) => {
          const active = selectedLabel === opt.label
          return (
            <GlassPanel
              key={opt.label}
              className={`flex flex-col justify-between space-y-4 ${
                active ? 'border-[#FFD60A]' : 'border-white/25'
              }`}
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-doto text-4xl font-extrabold text-[#FFD60A]">
                    {opt.label}
                  </span>
                  <StatusTag tone={active ? 'active' : 'outline'}>
                    {locked && active ? 'LOCKED' : active ? 'SELECTED' : 'SEALED'}
                  </StatusTag>
                </div>
                <p className="font-mono-tech text-xs text-white">{opt.packageRef}</p>
                <p className="text-xs text-[#A1A1AA]">{opt.description}</p>
                <p className="font-mono-tech text-[11px] text-[#66666C]">
                  Sealed Digest: {opt.digest}
                </p>
              </div>
              <Button
                size="sm"
                variant={active ? 'primary' : 'secondary'}
                disabled={locked}
                onClick={() => setSelectedLabel(opt.label)}
              >
                {locked && active
                  ? 'Selection Locked'
                  : active
                    ? `Option ${opt.label} Chosen`
                    : `Select Option ${opt.label}`}
              </Button>
            </GlassPanel>
          )
        })}
      </div>

      <GlassPanel className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1 text-xs">
          <div className="flex items-center gap-2">
            {locked ? (
              <Lock className="h-4 w-4 text-[#FFD60A]" />
            ) : (
              <ShieldCheck className="h-4 w-4 text-[#FFD60A]" />
            )}
            <span className="font-semibold text-white">
              Status:{' '}
              {locked
                ? `Option ${selectedLabel} Finalized & Frozen`
                : `Option ${selectedLabel} Ready for Signed Submission`}
            </span>
          </div>
          <p className="font-mono-tech text-[11px] text-[#A1A1AA]">
            Selection Deadline: {formatTimestamp(examConfig.scheduledReleaseAt)} · Fallback policy: deterministic slot C if unsubmitted
          </p>
        </div>

        <Button
          size="sm"
          variant="primary"
          disabled={locked}
          onClick={() => setConfirmOpen(true)}
        >
          <CheckCircle2 className="h-3.5 w-3.5" />
          {locked ? 'Selection Committed' : `Submit Signed Selection (${selectedLabel})`}
        </Button>
      </GlassPanel>

      <ConfirmationDialog
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        onConfirm={handleConfirmSelection}
        title={`Confirm Signed Blind Selection (${selectedLabel})`}
        description={`Once submitted for ${centreId}, Option ${selectedLabel} cannot be changed unless backend policy explicitly unlocks re-selection.`}
        confirmLabel={`Lock Option ${selectedLabel}`}
        loading={submitting}
      />
    </div>
  )
}
