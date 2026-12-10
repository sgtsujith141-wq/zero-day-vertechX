import { useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Modal } from '@/components/ui/Modal'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'

export function ReauthModal({
  open,
  actionLabel,
  onClose,
  onConfirmed,
}: {
  open: boolean
  actionLabel: string
  onClose: () => void
  onConfirmed: () => void
}) {
  const session = useAegisStore((s) => s.session)
  const [secret, setSecret] = useState('aegis-demo')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleConfirm() {
    if (!session) return
    setLoading(true)
    setError(null)
    try {
      await getServices().auth.reauthenticate(session, secret)
      onConfirmed()
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reauthentication failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Step-Up Reauthentication Required"
      subtitle={`Confirm synthetic credential before executing: ${actionLabel}`}
      size="sm"
      footer={
        <>
          <Button size="sm" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" variant="primary" loading={loading} onClick={handleConfirm}>
            Verify & Proceed
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <div className="flex items-center gap-2 rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-2.5 text-xs text-[var(--aegis-text-secondary)]">
          <ShieldCheck className="h-4 w-4 text-[#FF6B2B]" />
          <span>
            Signed in as <strong className="text-[var(--aegis-text-primary)]">{session?.user.displayName}</strong>
          </span>
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-[var(--aegis-text-secondary)]">
            Synthetic Credential (demo: <code className="font-mono-tech">aegis-demo</code>)
          </label>
          <Input
            type="password"
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleConfirm()
            }}
          />
        </div>
        {error && <p className="text-xs text-[#F87171]">{error}</p>}
      </div>
    </Modal>
  )
}
