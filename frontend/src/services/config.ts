export type DataMode = 'mock' | 'live'

export interface AppRuntimeConfig {
  dataMode: DataMode
  apiBaseUrl: string
  authProvider: 'mock' | 'http'
  examProvider: 'mock' | 'tcs_ion_future'
  securityProvider: 'browser' | 'native'
  appEnv: string
  mockLatencyMs: number
}

export function getRuntimeConfig(): AppRuntimeConfig {
  const env = import.meta.env
  return {
    dataMode: env.VITE_DATA_MODE === 'live' ? 'live' : 'mock',
    apiBaseUrl: env.VITE_API_BASE_URL || 'http://localhost:8000',
    authProvider: env.VITE_AUTH_PROVIDER === 'http' ? 'http' : 'mock',
    examProvider: env.VITE_EXAM_PROVIDER === 'tcs_ion_future' ? 'tcs_ion_future' : 'mock',
    securityProvider: env.VITE_SECURITY_PROVIDER === 'native' ? 'native' : 'browser',
    appEnv: env.VITE_APP_ENV || 'development',
    mockLatencyMs: Number(env.VITE_MOCK_LATENCY_MS ?? 120),
  }
}
