import { contextBridge, ipcRenderer } from 'electron'
import { isAllowedIpcChannel, type AllowedIpcChannel } from './ipcSchema'

function safeInvoke<T>(channel: AllowedIpcChannel, payload?: unknown): Promise<T> {
  if (!isAllowedIpcChannel(channel)) {
    return Promise.reject(new Error(`Blocked unauthorized IPC channel: ${channel}`))
  }
  return ipcRenderer.invoke(channel, payload) as Promise<T>
}

contextBridge.exposeInMainWorld('ghostShieldBridge', {
  getCapabilities: () => safeInvoke('ghostshield:get-capabilities'),
  setFullscreen: (enabled: boolean) => safeInvoke('ghostshield:set-fullscreen', { enabled }),
  requestTerminate: (reason: string) => safeInvoke('ghostshield:request-terminate', { reason }),
})
