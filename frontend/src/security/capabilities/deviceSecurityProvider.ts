export type CapabilityState =
  | 'available'
  | 'unavailable'
  | 'enabled'
  | 'disabled'
  | 'verification_pending'
  | 'failed'

export interface SecurityCapabilityItem {
  id:
    | 'native_client'
    | 'fullscreen'
    | 'capture_exclusion'
    | 'external_display_detection'
    | 'clipboard_policy'
    | 'focus_monitoring'
    | 'managed_device_status'
    | 'secure_exam_environment'
    | 'device_attestation'
    | 'tcs_ion_integration'
  label: string
  requestedByPolicy: boolean
  state: CapabilityState
  verifiedEnforcement: boolean
  detail: string
}

export interface DeviceSecurityReport {
  runtime: 'browser_dev' | 'electron_native'
  platform: string
  capabilities: SecurityCapabilityItem[]
  isDevelopmentExceptionAllowed: boolean
}

export interface ExamStartPolicyGateResult {
  allowed: boolean
  missingMandatory: string[]
  devExceptionApplied: boolean
}

export interface NativeBridgeWindow {
  ghostShieldBridge?: {
    getCapabilities: () => Promise<{
      platform: string
      contentProtectionSupported: boolean
      contentProtectionEnabled: boolean
      externalDisplayCount: number
      fullscreen: boolean
      limitations: string[]
    }>
  }
}

export interface DeviceSecurityProvider {
  inspect(): Promise<DeviceSecurityReport>
  evaluateExamStartGate(
    report: DeviceSecurityReport,
    allowDevelopmentException: boolean
  ): ExamStartPolicyGateResult
}

/**
 * Discovers actual runtime capabilities from either an Electron preload bridge
 * or browser APIs. Never reports native OS enforcement as active inside a browser.
 */
export class RuntimeDeviceSecurityProvider implements DeviceSecurityProvider {
  async inspect(): Promise<DeviceSecurityReport> {
    const win = typeof window !== 'undefined' ? (window as unknown as NativeBridgeWindow) : undefined
    const native = win?.ghostShieldBridge

    if (native) {
      const caps = await native.getCapabilities()
      return {
        runtime: 'electron_native',
        platform: caps.platform,
        isDevelopmentExceptionAllowed: false,
        capabilities: [
          {
            id: 'native_client',
            label: 'Native Client',
            requestedByPolicy: true,
            state: 'enabled',
            verifiedEnforcement: true,
            detail: `Electron context-isolated runtime (${caps.platform})`,
          },
          {
            id: 'fullscreen',
            label: 'Fullscreen Mode',
            requestedByPolicy: true,
            state: caps.fullscreen ? 'enabled' : 'available',
            verifiedEnforcement: caps.fullscreen,
            detail: caps.fullscreen ? 'Native fullscreen active' : 'Fullscreen ready',
          },
          {
            id: 'capture_exclusion',
            label: 'Capture Exclusion',
            requestedByPolicy: true,
            state: caps.contentProtectionEnabled
              ? 'enabled'
              : caps.contentProtectionSupported
                ? 'disabled'
                : 'unavailable',
            verifiedEnforcement: caps.contentProtectionEnabled,
            detail: caps.limitations[0] ?? 'Native window protection API queried',
          },
          {
            id: 'external_display_detection',
            label: 'External Display Detection',
            requestedByPolicy: true,
            state: 'enabled',
            verifiedEnforcement: true,
            detail: `Detected ${caps.externalDisplayCount} external display(s)`,
          },
          {
            id: 'clipboard_policy',
            label: 'Clipboard Policy',
            requestedByPolicy: true,
            state: 'enabled',
            verifiedEnforcement: true,
            detail: 'Restricted inside exam window',
          },
          {
            id: 'focus_monitoring',
            label: 'Focus Monitoring',
            requestedByPolicy: true,
            state: 'enabled',
            verifiedEnforcement: true,
            detail: 'OS window blur/focus listeners active',
          },
          {
            id: 'managed_device_status',
            label: 'Managed Device Status',
            requestedByPolicy: true,
            state: 'verification_pending',
            verifiedEnforcement: false,
            detail: 'MDM enrollment proof requires institutional verification',
          },
          {
            id: 'secure_exam_environment',
            label: 'Secure Examination Environment',
            requestedByPolicy: true,
            state: 'available',
            verifiedEnforcement: false,
            detail: 'Requires kiosk/OS allowlist policy for production',
          },
          {
            id: 'device_attestation',
            label: 'Device Attestation',
            requestedByPolicy: true,
            state: 'unavailable',
            verifiedEnforcement: false,
            detail: 'Hardware TPM/SecureEnclave attestation endpoint pending M1',
          },
          {
            id: 'tcs_ion_integration',
            label: 'TCS iON Integration',
            requestedByPolicy: false,
            state: 'unavailable',
            verifiedEnforcement: false,
            detail: 'ExamConsoleAdapter boundary ready; vendor runtime not attached',
          },
        ],
      }
    }

    const hasDoc = typeof document !== 'undefined'
    const fullscreenSupported = hasDoc ? Boolean(document.fullscreenEnabled) : false

    return {
      runtime: 'browser_dev',
      platform: typeof navigator !== 'undefined' ? navigator.platform || 'browser' : 'node',
      isDevelopmentExceptionAllowed: true,
      capabilities: [
        {
          id: 'native_client',
          label: 'Native Client',
          requestedByPolicy: true,
          state: 'unavailable',
          verifiedEnforcement: false,
          detail: 'Running in ordinary browser; native host client not attached',
        },
        {
          id: 'fullscreen',
          label: 'Fullscreen Mode',
          requestedByPolicy: true,
          state: fullscreenSupported ? 'available' : 'unavailable',
          verifiedEnforcement: false,
          detail: fullscreenSupported ? 'Browser Fullscreen API available' : 'Fullscreen unsupported',
        },
        {
          id: 'capture_exclusion',
          label: 'Capture Exclusion',
          requestedByPolicy: true,
          state: 'unavailable',
          verifiedEnforcement: false,
          detail: 'OS screenshot/recorder exclusion unavailable in browser JavaScript',
        },
        {
          id: 'external_display_detection',
          label: 'External Display Detection',
          requestedByPolicy: true,
          state: 'unavailable',
          verifiedEnforcement: false,
          detail: 'Multi-screen topology requires native runtime or Window Management permission',
        },
        {
          id: 'clipboard_policy',
          label: 'Clipboard Policy',
          requestedByPolicy: true,
          state: 'enabled',
          verifiedEnforcement: false,
          detail: 'DOM copy/context-menu deterrent only (advisory)',
        },
        {
          id: 'focus_monitoring',
          label: 'Focus Monitoring',
          requestedByPolicy: true,
          state: hasDoc ? 'enabled' : 'unavailable',
          verifiedEnforcement: false,
          detail: 'Browser visibilitychange/blur listeners active (advisory)',
        },
        {
          id: 'managed_device_status',
          label: 'Managed Device Status',
          requestedByPolicy: true,
          state: 'unavailable',
          verifiedEnforcement: false,
          detail: 'Browser cannot attest MDM enrollment',
        },
        {
          id: 'secure_exam_environment',
          label: 'Secure Examination Environment',
          requestedByPolicy: true,
          state: 'unavailable',
          verifiedEnforcement: false,
          detail: 'Restricted OS kiosk unavailable in browser dev mode',
        },
        {
          id: 'device_attestation',
          label: 'Device Attestation',
          requestedByPolicy: true,
          state: 'unavailable',
          verifiedEnforcement: false,
          detail: 'Requires native hardware attestation',
        },
        {
          id: 'tcs_ion_integration',
          label: 'TCS iON Integration',
          requestedByPolicy: false,
          state: 'unavailable',
          verifiedEnforcement: false,
          detail: 'ExamConsoleAdapter boundary ready; vendor runtime not attached',
        },
      ],
    }
  }

  evaluateExamStartGate(
    report: DeviceSecurityReport,
    allowDevelopmentException: boolean
  ): ExamStartPolicyGateResult {
    const missingMandatory = report.capabilities
      .filter((c) => c.requestedByPolicy && !c.verifiedEnforcement)
      .map((c) => c.id)

    if (missingMandatory.length === 0) {
      return { allowed: true, missingMandatory: [], devExceptionApplied: false }
    }

    if (allowDevelopmentException && report.isDevelopmentExceptionAllowed) {
      return {
        allowed: true,
        missingMandatory,
        devExceptionApplied: true,
      }
    }

    return {
      allowed: false,
      missingMandatory,
      devExceptionApplied: false,
    }
  }
}
