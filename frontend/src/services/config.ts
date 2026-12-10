export type DataMode = 'mock' | 'live'
export type HostRole = 'central' | 'centre' | 'development'

export interface AppRuntimeConfig {
  dataMode: DataMode
  /** Central authority API origin ('' = same origin as this page). */
  apiBaseUrl: string
  /** Centre-local examination server origin ('' = same origin; null = no centre server on this host). */
  localApiBaseUrl: string | null
  /** Which host served this frontend (main PC = central, candidate laptop = centre). */
  hostRole: HostRole
  centreId: string | null
  authProvider: 'mock' | 'http'
  examProvider: 'mock' | 'tcs_ion_future'
  securityProvider: 'browser' | 'native'
  appEnv: string
  mockLatencyMs: number
  /** True when the serving host supplied /runtime-config.json (production deployment). */
  fromHost: boolean
}

/**
 * Runtime configuration supplied by the serving host (backend or centre server) at /runtime-config.json.
 * A host-supplied config is authoritative: a live deployment can never be switched back to mock data by
 * build-time variables. In development (Vite dev server) the VITE_* variables apply instead.
 */
interface HostRuntimeConfig {
  data_mode: 'live'
  central_api_url: string
  local_api_url: string | null
  host_role: 'central' | 'centre'
  centre_id: string | null
}

let hostConfig: HostRuntimeConfig | null = null

export async function loadHostRuntimeConfig(): Promise<void> {
  try {
    const res = await fetch('/runtime-config.json', { cache: 'no-store' })
    if (!res.ok) return
    const body = (await res.json()) as HostRuntimeConfig
    if (body && body.data_mode === 'live') hostConfig = body
  } catch {
    // No host config (Vite dev server or static preview): build-time configuration applies.
  }
}

export function getRuntimeConfig(): AppRuntimeConfig {
  const env = import.meta.env
  if (hostConfig) {
    return {
      dataMode: 'live',
      apiBaseUrl: hostConfig.central_api_url,
      localApiBaseUrl: hostConfig.local_api_url,
      hostRole: hostConfig.host_role,
      centreId: hostConfig.centre_id,
      authProvider: 'http',
      examProvider: 'mock',
      securityProvider: env.VITE_SECURITY_PROVIDER === 'native' ? 'native' : 'browser',
      appEnv: 'live-deployment',
      mockLatencyMs: 0,
      fromHost: true,
    }
  }
  const live = env.VITE_DATA_MODE === 'live'
  return {
    dataMode: live ? 'live' : 'mock',
    apiBaseUrl: env.VITE_API_BASE_URL ?? 'http://localhost:8000',
    localApiBaseUrl: env.VITE_LOCAL_API_BASE_URL ?? null,
    hostRole: 'development',
    centreId: env.VITE_CENTRE_ID ?? null,
    authProvider: live || env.VITE_AUTH_PROVIDER === 'http' ? 'http' : 'mock',
    examProvider: env.VITE_EXAM_PROVIDER === 'tcs_ion_future' ? 'tcs_ion_future' : 'mock',
    securityProvider: env.VITE_SECURITY_PROVIDER === 'native' ? 'native' : 'browser',
    appEnv: env.VITE_APP_ENV || 'development',
    mockLatencyMs: Number(env.VITE_MOCK_LATENCY_MS ?? 120),
    fromHost: false,
  }
}

export function isLiveMode(): boolean {
  return getRuntimeConfig().dataMode === 'live'
}
