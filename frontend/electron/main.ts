import path from 'node:path'
import { app, BrowserWindow, ipcMain, screen } from 'electron'
import {
  getPlatformCaptureProfile,
  isAllowedIpcChannel,
  isTrustedRendererOrigin,
  type NativePlatform,
} from './ipcSchema'

const ALLOWED_ORIGIN = process.env.AEGIS_RENDERER_URL ?? 'http://localhost:5173'
const USE_DIST_FILE = process.env.AEGIS_ELECTRON_USE_DIST === '1'
const SMOKE_MODE = process.env.AEGIS_ELECTRON_SMOKE === '1'

let mainWindow: BrowserWindow | null = null

function createExamWindow() {
  const win = new BrowserWindow({
    width: 1440,
    height: 900,
    fullscreen: !SMOKE_MODE,
    show: !SMOKE_MODE,
    kiosk: false,
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      devTools: !app.isPackaged && !SMOKE_MODE,
      preload: path.join(__dirname, 'preload.js'),
    },
  })

  const platform = (
    process.platform === 'win32' || process.platform === 'darwin' ? process.platform : 'linux'
  ) as NativePlatform

  let protectionApplied = false
  if (platform === 'darwin' || platform === 'win32') {
    win.setContentProtection(true)
    protectionApplied = true
  }

  // Lock navigation and prevent arbitrary popup windows
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', (event, targetUrl) => {
    if (!USE_DIST_FILE && !isTrustedRendererOrigin(targetUrl, ALLOWED_ORIGIN)) {
      event.preventDefault()
    }
  })

  if (USE_DIST_FILE) {
    void win.loadFile(path.join(__dirname, '..', 'dist', 'index.html'))
  } else {
    void win.loadURL(ALLOWED_ORIGIN)
  }

  mainWindow = win
  return { win, platform, protectionApplied }
}

ipcMain.handle('ghostshield:get-capabilities', (event) => {
  const senderUrl = event.senderFrame?.url ?? ''
  if (!USE_DIST_FILE && !isTrustedRendererOrigin(senderUrl, ALLOWED_ORIGIN)) {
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
  if (!USE_DIST_FILE && !isTrustedRendererOrigin(senderUrl, ALLOWED_ORIGIN)) {
    throw new Error('Rejected untrusted IPC sender origin')
  }
  mainWindow?.setFullScreen(Boolean(payload?.enabled))
  return Boolean(mainWindow?.isFullScreen())
})

ipcMain.handle('ghostshield:request-terminate', (event) => {
  const senderUrl = event.senderFrame?.url ?? ''
  if (!USE_DIST_FILE && !isTrustedRendererOrigin(senderUrl, ALLOWED_ORIGIN)) {
    throw new Error('Rejected untrusted IPC sender origin')
  }
  app.quit()
  return true
})

app.whenReady().then(async () => {
  const { win, platform, protectionApplied } = createExamWindow()

  screen.on('display-added', () => {
    mainWindow?.webContents.send('ghostshield:display-changed', {
      count: screen.getAllDisplays().length,
    })
  })

  if (SMOKE_MODE) {
    setTimeout(() => {
      console.error('Smoke test timeout')
      app.exit(1)
    }, 8000)

    win.webContents.once('did-finish-load', async () => {
      try {
        const hasBridge = await win.webContents.executeJavaScript(
          'Boolean(window.ghostShieldBridge)'
        )
        const hasNodeRequire = await win.webContents.executeJavaScript(
          'typeof window.require === "undefined" && typeof process === "undefined"'
        )
        const caps = await win.webContents.executeJavaScript(
          'window.ghostShieldBridge.getCapabilities()'
        )
        console.log(
          JSON.stringify({
            electronVersion: process.versions.electron,
            chromeVersion: process.versions.chrome,
            platform,
            protectionApplied,
            contextIsolationAndNoNode: hasNodeRequire,
            preloadBridgeExposed: hasBridge,
            capabilities: caps,
          })
        )
        app.exit(0)
      } catch (err) {
        console.error(err)
        app.exit(1)
      }
    })
  }
})
