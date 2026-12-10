# Managed Examination Environment & TCS iON Integration Readiness

## 1. Managed Examination Deployment Architecture (P2)
During development, VerteX AEGIS runs independently in browser mock mode without modifying the host OS. For institutional deployment inside a restricted examination hall:
- **Dedicated Local Account & Kiosk Session**: Non-privileged exam OS account launching the Electron native shell (`frontend/electron/main.ts`) with `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, navigation locked to `ALLOWED_ORIGIN`, and new popups denied.
- **Application Allowlisting & Network Policy**: Firewall permits only local centre server (`/local/v1/*`) and authorized central release endpoints (`/api/v1/*`); external internet access disabled.
- **Capture Exclusion Profiles**:
  - Windows (`win32`): `BrowserWindow.setContentProtection(true)` -> `WDA_EXCLUDEFROMCAPTURE` (verified only on native Windows host; cannot block external phone cameras).
  - macOS (`darwin`): `BrowserWindow.setContentProtection(true)` -> `NSWindowSharingNone` (windowServer/ScreenCaptureKit exclusion; bypassable by external photography or privileged kernel/accessibility capture).
  - Linux (`linux`): Standard X11/Wayland lacks universal capture exclusion; marked `unsupported_compositor` until a restricted Wayland kiosk compositor is attached.
- **Accommodations**: Supervised accessibility exceptions (screen magnification, high-contrast/reduced-motion) remain authorized via invigilator policy rather than unverified candidate toggles.

## 2. TCS iON Integration Boundary (`ExamConsoleAdapter`)
- All temporary exam UI interactions go through `ExamConsoleAdapter` (`src/features/student/examConsoleAdapter.ts`).
- Proprietary TCS iON internals are never copied, reverse-engineered, or injected.
- **Required Vendor Cooperation**: Signed paper handoff interface, session start/resume lifecycle hook matching GhostKill states, and response-sync webhook/IPC contract coordinated with Member 1.
