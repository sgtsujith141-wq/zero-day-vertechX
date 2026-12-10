# VerteX AEGIS — Frontend Runtime Feature & Security Scope Status

Audited against `m4/aegis-frontend` and `origin/m1/phase5-m3-integration` (`f411a07`, schema `v1.1.0` / `forensic-1.0.0`).

## Intentionally Removed from Product Scope
- **Face detection**: Removed by product decision (no camera access or ML face models).
- **Face recognition**: Removed by product decision.
- **Fingerprint authorization & WebAuthn biometric harness**: Removed by product decision (`webAuthnHarness.ts` deleted; roles use non-biometric factors).
- **Automated phone and person detection**: Removed by product decision.
- **Camera surveillance**: Removed by product decision (no webcam requests during login or exam).
- **GhostEye**: Removed from active scope (`ghostEyeDetector.ts` deleted).

## Active Architecture & Integration Status
| Module / Capability | Integration Level | Runtime Verification & Source Files | Honest Limitations / Pending Dependencies |
|---|---|---|---|
| **GhostID (Identity & Access)** | Non-biometric Identity + Session Authorization | `src/features/identity/GhostIdWorkspace.tsx`, `src/features/auth/LoginPortalPage.tsx`, `src/mocks/fixtures/seedData.ts` | Supports password, 6-digit demo OTP, synthetic `DEMO-AADHAAR-*` reference, recovery codes, and reauthentication across all 10 roles |
| **SecurityEventPipeline** | Connected to Running Exam Session + Unit Tested | `src/security/pipeline/securityEventPipeline.ts`, `src/stores/aegisStore.ts`, `src/features/student/StudentExamPage.tsx` | Connects `GhostID`, `GhostShield`, `GhostOptics`, `GhostKill`, and `GhostSignal`; single-instance sync in mock mode |
| **AnswerOperationQueue & GhostKill** | Connected to Running Exam Session + Unit & E2E Tested | `src/features/student/answerQueue.ts`, `src/stores/aegisStore.ts`, `src/features/student/StudentExamPage.tsx` | Ordered sync, duplicate prevention, and suspension recovery without storing sensitive answers in `localStorage` |
| **RuntimeDeviceSecurityProvider** | Connected to Pre-Exam Gate + Unit Tested | `src/security/capabilities/deviceSecurityProvider.ts` wired into `StudentExamPage.tsx` | Browser mode honestly reports `native_client` & `capture_exclusion` as `unavailable` |
| **GhostShield Native Electron Client** | **Verified on macOS (`darwin` 27.2.1 / Electron `45.7.0`)** | `electron/main.ts`, `electron/preload.ts`, `electron/ipcSchema.ts`, `npm run electron:smoke` (`contextIsolationAndNoNode: true`, `preloadBridgeExposed: true`, `protectionApplied: true`) | Unattended macOS `screencapture` automation blocked on TCC Screen Recording permission; Windows/Linux native binaries untested on this host |
| **GhostSignal Incidents** | Connected + Unit & E2E Tested | `src/features/incidents/IncidentsPage.tsx` | Manual invigilator & policy incident reporting preserved; GhostBrain `/incidents` routes return HTTP `501` pending M1/M3 |
| **M1 Lifecycle, Secure Release & Forensics** | Integration-Ready + Contract Tested | `src/services/http/httpServices.ts` (`httpExamLifecycle`, `LocalOperatorBridge`, `submitLeakInvestigation`) | Requires live M1 FastAPI server (`VITE_DATA_MODE=live`); `GhostTrace` parses `adapter_mode`, `evidence_bundle_id`, and `scoreKind` |
| **GhostOptics & GhostMark** | Prototype Harness + Unit Tested | `opticsExperiment.ts`, `watermarkRobustness.ts`, `GhostOpticsSurface.tsx` | Controlled physical camera/OCR testing via manually supplied images; static CSS/SVG cannot prevent OS/camera capture |
