import path from 'node:path'
import { app, BrowserWindow, ipcMain, screen } from 'electron'
import {
  getPlatformCaptureProfile,
  isAllowedIpcChannel,
  isTrustedRendererOrigin,
  type NativePlatform,
} from './ipcSchema'

const ALLOWED_ORIGIN = process.env.AEGIS_RENDERER_URL ?? 'http://localhost:5173'

let mainWindow: BrowserWindow | null = null

function createExamWindow() {
  const win = new BrowserWindow({
    width: 1440,
    height: 900,
    fullscreen: true,
    kiosk: false,
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  })

  const platform = (
    process.platform === 'win32' || process.platform === 'darwin' ? process.platform : 'linux'
  ) as NativePlatform

  if (platform === 'darwin' || platform === 'win32') {
    win.setContentProtection(true)
  }

  // Lock navigation and prevent arbitrary popup windows
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', (event, targetUrl) => {
    if (!isTrustedRendererOrigin(targetUrl, ALLOWED_ORIGIN)) {
      event.preventDefault()
    }
  })

  win.loadURL(ALLOWED_ORIGIN)
  mainWindow = win
}

ipcMain.handle('ghostshield:get-capabilities', (event) => {
  const senderUrl = event.senderFrame?.url ?? ''
  if (!isTrustedRendererOrigin(senderUrl, ALLOWED_ORIGIN)) {
    throw new Error('Rejected untrusted IPC sender origin')
  }
  const platform = (
    process.platform === 'win32' || process.platform === 'darwin' ? process.platform : 'linux'
  ) as NativePlatform
  const profile = getPlatformCaptureProfile(platform, platform !== 'linux')
  const displays = screen.getAllDisplays()
  return {
    platform,
    contentProtectionSupported: profile.platformAvailable,
    contentProtectionEnabled: profile.enabled,
    externalDisplayCount: Math.max(0, displays.length - 1),
    fullscreen: Boolean(mainWindow?.isFullScreen()),
    limitations: profile.knownBypassAndLimitations,
  }
})

ipcMain.handle('ghostshield:set-fullscreen', (event, payload: { enabled?: boolean }) => {
  if (!isAllowedIpcChannel('ghostshield:set-fullscreen')) return false
  const senderUrl = event.senderFrame?.url ?? ''
  if (!isTrustedRendererOrigin(senderUrl, ALLOWED_ORIGIN)) {
    throw new Error('Rejected untrusted IPC sender origin')
  }
  mainWindow?.setFullScreen(Boolean(payload?.enabled))
  return Boolean(mainWindow?.isFullScreen())
})

app.whenReady().then(() => {
  createExamWindow()
  screen.on('display-added', () => {
    mainWindow?.webContents.send('ghostshield:display-changed', {
      count: screen.getAllDisplays().length,
    })
  })
})
