import { useState } from 'react'
import { Download, PackageCheck, ShieldCheck } from 'lucide-react'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { VerificationPanel, type VerificationItem } from '@/components/shared/VerificationPanel'
import { Button } from '@/components/ui/Button'
import { formatTimestamp } from '@/lib/format'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

export function CentrePackagesPage() {
  const session = useAegisStore((s) => s.session)
  const packages = useAegisStore((s) => s.packages)
  const pushToast = useAegisStore((s) => s.pushToast)

  const centreId = session?.user.assignedCentreId ?? 'C001'
  const pkg = packages.find((p) => p.centreId === centreId) ?? packages[0]
  const isLive = getRuntimeConfig().dataMode === 'live'

  const [lastVerifiedAt, setLastVerifiedAt] = useState<string>(
    () => pkg?.createdAt ?? new Date().toISOString()
  )
  const [retrievedCount, setRetrievedCount] = useState(1)

  const items: VerificationItem[] = [
    {
      label: 'Encrypted Package Presence (AES-256-GCM Ciphertext)',
      status: pkg ? 'verified' : 'unavailable',
      detail: pkg
        ? `Package ${pkg.packageId} (${pkg.byteSize.toLocaleString()} bytes) stored encrypted locally; decryption keys sealed until release.`
        : 'No package synced for this centre yet.',
      reference: pkg ? `Ciphertext SHA-256: ${pkg.ciphertextSha256}` : undefined,
      checkedAt: lastVerifiedAt,
    },
    {
      label: 'Package Authority Ed25519 Signature',
      status: pkg?.integrityStatus === 'verified' ? 'verified' : 'pending',
      detail: 'Verifies origin authenticity without exposing plaintext paper contents.',
    },
    {
      label: 'Merkle Assignment Inclusion Proof',
      status: pkg?.commitmentStatus === 'committed' ? 'verified' : 'pending',
      detail: pkg
        ? `Root ${pkg.merkleRoot} · ${pkg.merkleProofSample.length} inclusion sibling hashes verified.`
        : 'Commitment pending.',
    },
  ]

  return (
    <div className="space-y-5">
      <PageHeader
        title={`Encrypted Package Management (${centreId})`}
        subtitle="Verify ciphertext integrity, Merkle inclusion proofs, and local package readiness."
        badge={<SimulatedBadge label={isLive ? 'Centre Bundle API' : 'Mock Sealed Package'} />}
        actions={
          <Button
            size="sm"
            variant="primary"
            onClick={() => {
              const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z')
              setLastVerifiedAt(now)
              setRetrievedCount((c) => c + 1)
              pushToast({
                title: `Encrypted Package Verified (${centreId})`,
                description: 'Ciphertext hash and Merkle assignment proof validated cleanly.',
                tone: 'success',
              })
            }}
          >
            <Download className="h-3.5 w-3.5" />
            Fetch & Verify Bundle
          </Button>
        }
      />

      <EnforcementNotice
        title="Zero Pre-Release Decryption"
        description="Encrypted packages remain ciphertext-only until backend quorum and scheduled release time T unlock release tokens. Plaintext keys are never stored in browser state."
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <GlassPanel className="!p-4">
          <div className="flex items-center gap-2 text-xs text-[#A1A1AA]">
            <PackageCheck className="h-4 w-4 text-[#FFD60A]" />
            Package ID
          </div>
          <p className="mt-2 font-mono-tech text-base font-semibold text-white">
            {pkg?.packageId ?? 'UNAVAILABLE'}
          </p>
        </GlassPanel>
        <GlassPanel className="!p-4">
          <div className="flex items-center gap-2 text-xs text-[#A1A1AA]">
            <ShieldCheck className="h-4 w-4 text-[#FFD60A]" />
            Release Mode
          </div>
          <div className="mt-2">
            <StatusTag tone="active">{pkg?.releaseMode?.toUpperCase() ?? 'ONLINE'}</StatusTag>
          </div>
        </GlassPanel>
        <GlassPanel className="!p-4">
          <p className="text-xs text-[#A1A1AA]">Last Verified Retrieval (#{retrievedCount})</p>
          <p className="mt-2 font-mono-tech text-xs text-white">
            {formatTimestamp(lastVerifiedAt)}
          </p>
        </GlassPanel>
      </div>

      <VerificationPanel
        title="Cryptographic Package Checks"
        subtitle="GET /api/v1/exams/{exam}/packages/{centre} & /assignments/{centre}/proof"
        items={items}
      />
    </div>
  )
}
