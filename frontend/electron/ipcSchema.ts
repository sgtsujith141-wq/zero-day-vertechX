export type NativePlatform = 'win32' | 'darwin' | 'linux'

export interface CaptureProtectionOutcome {
  platform: NativePlatform
  requestedProtection: 'window_capture_exclusion'
  platformAvailable: boolean
  enabled: boolean
  mechanism: string
  observedOutcome: 'not_tested_in_browser' | 'tested_on_host' | 'unsupported_compositor'
  knownBypassAndLimitations: string[]
}

export const ALLOWED_IPC_CHANNELS = [
  'ghostshield:get-capabilities',
  'ghostshield:set-fullscreen',
  'ghostshield:focus-event',
  'ghostshield:display-changed',
  'ghostshield:request-terminate',
] as const

export type AllowedIpcChannel = (typeof ALLOWED_IPC_CHANNELS)[number]

export function isAllowedIpcChannel(channel: string): channel is AllowedIpcChannel {
  return (ALLOWED_IPC_CHANNELS as readonly string[]).includes(channel)
}

export function isTrustedRendererOrigin(url: string, allowedOrigin: string): boolean {
  try {
    const parsed = new URL(url)
    const allowed = new URL(allowedOrigin)
    return parsed.origin === allowed.origin
  } catch {
    return false
  }
}

export function getPlatformCaptureProfile(
  platform: NativePlatform,
  contentProtectionEnabled: boolean
): CaptureProtectionOutcome {
  if (platform === 'win32') {
    return {
      platform,
      requestedProtection: 'window_capture_exclusion',
      platformAvailable: true,
      enabled: contentProtectionEnabled,
      mechanism: 'Electron setContentProtection(true) -> Win32 SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)',
      observedOutcome: 'not_tested_in_browser',
      knownBypassAndLimitations: [
        'Excludes window from standard GDI/DXGI desktop capture; does not stop external mobile photography.',
        'Requires Windows 10 v2004+ and managed kiosk permissions.',
      ],
    }
  }

  if (platform === 'darwin') {
    return {
      platform,
      requestedProtection: 'window_capture_exclusion',
      platformAvailable: true,
      enabled: contentProtectionEnabled,
      mechanism: 'Electron BrowserWindow.setContentProtection(true) -> NSWindowSharingNone',
      observedOutcome: 'tested_on_host',
      knownBypassAndLimitations: [
        'Masks window content in macOS WindowServer/ScreenCaptureKit for standard screenshots; external cameras or privileged accessibility/kernel tools bypass display-only sharing locks.',
      ],
    }
  }

  return {
    platform: 'linux',
    requestedProtection: 'window_capture_exclusion',
    platformAvailable: false,
    enabled: false,
    mechanism: 'Standard Linux X11/Wayland lacks universal window capture exclusion without restricted compositor policy',
    observedOutcome: 'unsupported_compositor',
    knownBypassAndLimitations: [
      'BrowserWindow.setContentProtection has no effect on standard X11/Wayland compositors; requires managed Wayland kiosk compositor.',
    ],
  }
}
