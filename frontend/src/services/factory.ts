import { getRuntimeConfig } from '@/services/config'
import type { ServiceRegistry } from '@/services/contracts'
import { mockServices } from '@/services/mock/mockServices'

/**
 * Service registry for the design/demo (mock) build only. Live deployments use the real-API views in
 * src/features/live and src/services/live; they never call this registry. Reaching it in live mode is a
 * bug, so it fails loudly instead of silently serving fixtures or a hard-coded exam.
 */
export function getServices(): ServiceRegistry {
  if (getRuntimeConfig().dataMode === 'live') {
    throw new Error('legacy service registry is not available in a live deployment (use src/services/live)')
  }
  return mockServices
}
