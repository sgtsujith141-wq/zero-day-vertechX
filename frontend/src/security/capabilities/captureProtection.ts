import type { DeploymentMode, SecurityCapabilityReport } from '@/types/generated/contracts'

export type CaptureSecurityEventKind =
  | 'visibility_hidden'
  | 'window_blur'
  | 'context_menu_blocked'
  | 'clipboard_blocked'
  | 'fullscreen_exited'

export interface CaptureSecurityEvent {
  kind: CaptureSecurityEventKind
  timestamp: string
  detail: string
}

export interface CaptureProtectionStatus {
  enabled: boolean
  mode: DeploymentMode
  nativeEnforcement: boolean
  fullscreenActive: boolean
  eventCount: number
}

export interface CaptureProtectionProvider {
  readonly providerName: string
  readonly mode: DeploymentMode
  discoverCapabilities(): SecurityCapabilityReport
  enable(targetElement?: HTMLElement | null): Promise<CaptureProtectionStatus>
  disable(): Promise<CaptureProtectionStatus>
  getStatus(): CaptureProtectionStatus
  isNativeEnforcementAvailable(): boolean
  onSecurityEvent(listener: (event: CaptureSecurityEvent) => void): () => void
}

/**
 * Browser Development Implementation.
 * Honest about browser limitations: CSS/DOM deterrents do NOT block OS screenshots
 * or external cameras. Native OS capture exclusion requires a managed client.
 */
export class BrowserCaptureProtectionProvider implements CaptureProtectionProvider {
  readonly providerName = 'BrowserDeterrentProvider (Dev Mode)'
  readonly mode: DeploymentMode = 'browser_dev'

  private enabled = false
  private eventCount = 0
  private listeners = new Set<(event: CaptureSecurityEvent) => void>()
  private cleanupFns: Array<() => void> = []

  discoverCapabilities(): SecurityCapabilityReport {
    const hasDoc = typeof document !== 'undefined'
    const hasNav = typeof navigator !== 'undefined'
    return {
      deploymentMode: 'browser_dev',
      nativeEnforcementAvailable: false,
      osAttestationAvailable: false,
      fullscreenSupported: hasDoc ? Boolean(document.fullscreenEnabled) : false,
      clipboardRestricted: true,
      visibilityDetectionActive: hasDoc,
      webcamApiAvailable: hasNav ? Boolean(navigator.mediaDevices?.getUserMedia) : false,
      webAuthnAvailable: typeof window !== 'undefined' ? Boolean(window.PublicKeyCredential) : false,
      limitations: [
        'Browser JavaScript cannot block OS-level screenshots, screen recorders, or external cameras.',
        'Native capture exclusion (Windows SetWindowDisplayAffinity / Linux restricted compositor) is unavailable in browser mode.',
        'Text-selection and context-menu deterrents are advisory only and preserve keyboard accessibility.',
      ],
    }
  }

  isNativeEnforcementAvailable(): boolean {
    return false
  }

  getStatus(): CaptureProtectionStatus {
    return {
      enabled: this.enabled,
      mode: this.mode,
      nativeEnforcement: false,
      fullscreenActive: typeof document !== 'undefined' ? Boolean(document.fullscreenElement) : false,
      eventCount: this.eventCount,
    }
  }

  onSecurityEvent(listener: (event: CaptureSecurityEvent) => void): () => void {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }

  private emit(kind: CaptureSecurityEventKind, detail: string) {
    this.eventCount += 1
    const event: CaptureSecurityEvent = {
      kind,
      timestamp: new Date().toISOString(),
      detail,
    }
    for (const listener of this.listeners) {
      listener(event)
    }
  }

  async enable(targetElement?: HTMLElement | null): Promise<CaptureProtectionStatus> {
    if (this.enabled) return this.getStatus()
    this.enabled = true

    if (typeof document !== 'undefined') {
      const onVisibility = () => {
        if (document.hidden) {
          this.emit('visibility_hidden', 'Document visibility changed to hidden during protected session.')
        }
      }
      const onBlur = () => {
        this.emit('window_blur', 'Browser window lost focus during protected session.')
      }
      const onFullscreen = () => {
        if (!document.fullscreenElement) {
          this.emit('fullscreen_exited', 'Fullscreen mode exited.')
        }
      }
      document.addEventListener('visibilitychange', onVisibility)
      window.addEventListener('blur', onBlur)
      document.addEventListener('fullscreenchange', onFullscreen)

      this.cleanupFns.push(() => {
        document.removeEventListener('visibilitychange', onVisibility)
        window.removeEventListener('blur', onBlur)
        document.removeEventListener('fullscreenchange', onFullscreen)
      })

      if (targetElement) {
        const onContext = (e: MouseEvent) => {
          e.preventDefault()
          this.emit('context_menu_blocked', 'Context menu prevented inside protected exam region.')
        }
        const onCopy = (e: ClipboardEvent) => {
          e.preventDefault()
          this.emit('clipboard_blocked', 'Clipboard copy prevented inside protected exam region.')
        }
        targetElement.addEventListener('contextmenu', onContext)
        targetElement.addEventListener('copy', onCopy)
        this.cleanupFns.push(() => {
          targetElement.removeEventListener('contextmenu', onContext)
          targetElement.removeEventListener('copy', onCopy)
        })
      }
    }

    return this.getStatus()
  }

  async disable(): Promise<CaptureProtectionStatus> {
    this.enabled = false
    for (const fn of this.cleanupFns) fn()
    this.cleanupFns = []
    return this.getStatus()
  }
}

/**
 * Future native adapter descriptors (unavailable in browser_dev mode).
 */
export const FUTURE_SECURITY_ADAPTERS = [
  {
    id: 'electron-native',
    name: 'Electron Native Capture Protection',
    mode: 'native_secure_client' as DeploymentMode,
    available: false,
    reason: 'Requires packaged Electron runtime with setContentProtection(true).',
  },
  {
    id: 'windows-capture-exclusion',
    name: 'Windows WDA_EXCLUDEFROMCAPTURE',
    mode: 'native_secure_client' as DeploymentMode,
    available: false,
    reason: 'Requires native Windows Win32 host bridge.',
  },
  {
    id: 'linux-restricted-compositor',
    name: 'Restricted Linux Wayland/X11 Compositor',
    mode: 'restricted_exam_os' as DeploymentMode,
    available: false,
    reason: 'Requires managed AEGIS Examination OS image.',
  },
  {
    id: 'tcs-ion-console',
    name: 'Authorized TCS iON Test Console Bridge',
    mode: 'restricted_exam_os' as DeploymentMode,
    available: false,
    reason: 'Pending authorized TCS iON integration contract.',
  },
]

export const browserCaptureProvider = new BrowserCaptureProtectionProvider()
