import { contextBridge, ipcRenderer } from 'electron'

// Inline allowlist because sandboxed preload scripts cannot require relative modules.
const ALLOWED_CHANNELS = new Set([
  'ghostshield:get-capabilities',
  'ghostshield:set-fullscreen',
  'ghostshield:request-terminate',
])

function safeInvoke<T>(channel: string, payload?: unknown): Promise<T> {
  if (!ALLOWED_CHANNELS.has(channel)) {
    return Promise.reject(new Error(`Blocked unauthorized IPC channel: ${channel}`))
  }
  return ipcRenderer.invoke(channel, payload) as Promise<T>
}

contextBridge.exposeInMainWorld('ghostShieldBridge', {
  getCapabilities: () => safeInvoke('ghostshield:get-capabilities'),
  setFullscreen: (enabled: boolean) => safeInvoke('ghostshield:set-fullscreen', { enabled }),
  requestTerminate: (reason: string) => safeInvoke('ghostshield:request-terminate', { reason }),
})
