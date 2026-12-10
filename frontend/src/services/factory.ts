import { getRuntimeConfig } from '@/services/config'
import type { ServiceRegistry } from '@/services/contracts'
import { httpServices } from '@/services/http/httpServices'
import { mockServices } from '@/services/mock/mockServices'

export function getServices(): ServiceRegistry {
  const { dataMode } = getRuntimeConfig()
  return dataMode === 'live' ? httpServices : mockServices
}
