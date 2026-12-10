import { ConnectionIndicator } from '@/components/shared/ConnectionIndicator'
import { useCentralHealth, useLocalStatus } from '@/services/live/hooks'
import { localApiConfigured } from '@/services/live/liveApi'

/** Real connectivity, measured by polling: central /health and (on a centre host) /local/v1/status. */
export function LiveConnectionStatus({ showCentral = true }: { showCentral?: boolean }) {
  const health = useCentralHealth()
  const local = useLocalStatus()
  return (
    <div className="flex items-center gap-2">
      {showCentral && (
        <ConnectionIndicator
          label="Central"
          status={health.isError ? 'offline' : health.data ? 'online' : 'unavailable'}
          detail={health.isError ? 'unreachable' : undefined}
        />
      )}
      {localApiConfigured() && (
        <ConnectionIndicator
          label="Centre server"
          status={local.isError ? 'offline' : local.data ? 'online' : 'unavailable'}
          detail={
            local.data
              ? `${local.data.centre_id} · ${local.data.stage}${local.data.connectivity === 'offline' ? ' · central link offline' : ''}`
              : undefined
          }
        />
      )}
    </div>
  )
}
