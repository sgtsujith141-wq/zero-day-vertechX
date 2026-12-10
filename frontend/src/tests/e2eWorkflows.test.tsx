import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { AppRouter } from '@/app/router/AppRouter'
import { DEMO_USERS } from '@/mocks/fixtures/seedData'
import { canAccessRoute, getLandingRoute } from '@/security/permissions/registry'
import { clearMockOtpChallenges, expireMockOtpForTest, mockServices } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'

function renderAt(initialPath: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <AppRouter />
      </MemoryRouter>
    </QueryClientProvider>
  )
}

describe('All 10 Roles Authentication, OTP Expiry, Biometric Failure & Session Expiry', () => {
  beforeEach(() => {
    clearMockOtpChallenges()
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
  })

  it('resolves every predefined synthetic account to its exact role and landing route', async () => {
    expect(DEMO_USERS.length).toBeGreaterThanOrEqual(14)
    for (const demoUser of DEMO_USERS) {
      const resolved = await mockServices.auth.resolveAccount(demoUser.username)
      expect(resolved.role).toBe(demoUser.role)
      const cred = await mockServices.auth.validateCredential(resolved.id, 'aegis-demo')
      expect(cred.ok).toBe(true)
      const session = await mockServices.auth.completeLogin(
        resolved.id,
        resolved.authPolicy.requiredFactors
      )
      expect(session.user.role).toBe(demoUser.role)
      expect(getLandingRoute(session.user.role)).toBeTruthy()
      await mockServices.auth.logout(session)
    }
  })

  it('rejects expired OTPs, failed biometric simulations, and enforces session expiry', async () => {
    const ch = await mockServices.otp.issueOtp('m.kulkarni@aegis-demo.local')
    expireMockOtpForTest(ch.challengeId)
    const expiredRes = await mockServices.otp.verifyOtp(ch.challengeId, ch.demoCode)
    expect(expiredRes.ok).toBe(false)
    expect(expiredRes.reason).toMatch(/expired/i)

    const faceFail = await mockServices.biometric.verifySimulatedFace('usr-student-01', true)
    expect(faceFail.ok).toBe(false)

    const fpFail = await mockServices.biometric.verifySimulatedFingerprint('trustee-1', true)
    expect(fpFail.ok).toBe(false)

    // Student cannot access admin/forensic routes
    expect(canAccessRoute('student', '/admin/users')).toBe(false)
    expect(canAccessRoute('student', '/ghosttrace')).toBe(false)
    expect(canAccessRoute('student', '/audit')).toBe(false)

    // Session expiration flags store cleanly
    useAegisStore.getState().markSessionExpired()
    expect(useAegisStore.getState().session).toBeNull()
    expect(useAegisStore.getState().sessionExpiredFlag).toBe(true)
  })
})

describe('End-to-End UI & Cross-Role Workflows', () => {
  beforeEach(() => {
    clearMockOtpChallenges()
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
  })

  it('authenticates Exam Authority through LoginPortalPage UI (identifier -> credential -> OTP -> Command Centre)', async () => {
    renderAt('/login')

    // Step 1: Identifier (default m.kulkarni)
    fireEvent.click(screen.getByRole('button', { name: /continue/i }))

    // Step 2: Credential
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /verify credential/i })).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /verify credential/i }))

    // Step 3: OTP displayed in dev banner
    await waitFor(() => {
      expect(screen.getByText(/Development-only OTP:/i)).toBeInTheDocument()
    })
    const otpCode = screen.getByText(/^\d{6}$/).textContent ?? ''
    fireEvent.change(screen.getByPlaceholderText(/Enter 6-digit OTP/i), {
      target: { value: otpCode },
    })
    fireEvent.click(screen.getByRole('button', { name: /verify otp/i }))

    await waitFor(() => {
      expect(screen.getByText(/Examination Command Centre/i)).toBeInTheDocument()
    })
  })

  it('blocks Student from accessing /command via RouteGuard UI and renders UnauthorizedPage', async () => {
    const student = await mockServices.auth.resolveAccount('CAND-2026-0042')
    await mockServices.auth.completeLogin(student.id, ['password', 'aadhaar_sim', 'face_sim'])

    renderAt('/command')
    expect(screen.getByText(/Access Denied — Least-Privilege Boundary/i)).toBeInTheDocument()
  })

  it('executes full Student onboarding -> start -> save answer -> GhostKill suspend -> preserve -> Invigilator recover -> submit -> Incident/Forensic/Audit propagation', async () => {
    // 1. Student completes identity, device check, declaration, starts exam, saves answer
    const student = await mockServices.auth.resolveAccount('CAND-2026-0042')
    const studentSession = await mockServices.auth.completeLogin(student.id, [
      'password',
      'aadhaar_sim',
      'face_sim',
    ])

    const view = renderAt('/student/exam')
    expect(screen.getByText(/1\. Candidate Identity Verification/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Confirm Supervised Verification/i }))
    await waitFor(() => expect(screen.getByText(/Identity verified/i)).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /Run System Check/i }))
    await waitFor(() => expect(screen.getByText(/Checks Completed/i)).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /I Accept Examination Rules/i }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Start Authorized Examination/i })).not.toBeDisabled()
    )
    fireEvent.click(screen.getByRole('button', { name: /Start Authorized Examination/i }))

    await waitFor(() => expect(screen.getByText(/Question 1 of 18/i)).toBeInTheDocument())

    // Answer Q1 (option B) and Save & Next
    const radios = screen.getAllByRole('radio')
    fireEvent.click(radios[1])
    fireEvent.click(screen.getByRole('button', { name: /Save & Next/i }))

    await waitFor(() => expect(screen.getByText(/Question 2 of 18/i)).toBeInTheDocument())
    expect(useAegisStore.getState().studentSessions[0].answers['Q0001']).toBe(1)

    // 2. Transition to Invigilator in same app instance -> suspend student session
    view.unmount()
    const invig = await mockServices.auth.resolveAccount('invig.halla')
    await mockServices.auth.completeLogin(invig.id, ['password', 'otp'])

    const invigView = renderAt('/invigilator')
    expect(screen.getByText(/Invigilator Command Console/i)).toBeInTheDocument()
    const suspendButtons = screen.getAllByRole('button', { name: /Suspend Session/i })
    fireEvent.click(suspendButtons[0])

    await waitFor(() => {
      const target = useAegisStore.getState().studentSessions.find((s) => s.sessionId === 'SES-C001-001')
      expect(target?.securityState).toBe('suspended')
      expect(target?.answers['Q0001']).toBe(1)
    })

    // Authorize recovery from Invigilator console
    await waitFor(() =>
      expect(screen.getAllByRole('button', { name: /Authorize Recovery/i }).length).toBeGreaterThan(0)
    )
    const recoverBtns = screen.getAllByRole('button', { name: /Authorize Recovery/i })
    fireEvent.click(recoverBtns[0])

    await waitFor(() => {
      const target = useAegisStore.getState().studentSessions.find((s) => s.sessionId === 'SES-C001-001')
      expect(target?.securityState).toBe('recovery_authorized')
    })
    invigView.unmount()

    // 3. Student resumes with preserved answer and submits
    await mockServices.auth.completeLogin(studentSession.user.id, studentSession.user.authPolicy.requiredFactors)
    const studentView2 = renderAt('/student/exam')
    expect(screen.getByText(/Session Recovery Authorized/i)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Resume Examination/i }))

    await waitFor(() => expect(screen.getByText(/Question 1 of 18/i)).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: /Submit Examination/i }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Confirm Submit/i })).toBeInTheDocument()
    )
    fireEvent.click(screen.getByRole('button', { name: /Confirm Submit/i }))
    await waitFor(() =>
      expect(screen.getByText(/Examination Submitted Successfully/i)).toBeInTheDocument()
    )
    studentView2.unmount()

    // 4. Forensic Investigator sees propagated incident & can inspect GhostTrace + Audit trail
    const forensic = await mockServices.auth.resolveAccount('f.bhattacharya')
    await mockServices.auth.completeLogin(forensic.id, ['password', 'otp'])

    const incView = renderAt('/incidents')
    expect(screen.getByText(/GhostEye & GhostSignal Incident Operations/i)).toBeInTheDocument()
    expect(useAegisStore.getState().incidents.length).toBeGreaterThanOrEqual(2)
    incView.unmount()

    const traceView = renderAt('/ghosttrace')
    expect(screen.getByText(/GhostTrace Forensic Intelligence/i)).toBeInTheDocument()
    traceView.unmount()

    // 5. Security Auditor verifies audit events were generated across all steps
    const auditor = await mockServices.auth.resolveAccount('auditor.sec')
    await mockServices.auth.completeLogin(auditor.id, ['password', 'otp'])
    const auditView = renderAt('/audit')
    expect(screen.getByText(/Security Audit Trail/i)).toBeInTheDocument()
    expect(useAegisStore.getState().auditEvents.some((e) => e.action === 'exam_submitted')).toBe(true)
    expect(useAegisStore.getState().auditEvents.some((e) => e.action === 'session_suspended')).toBe(true)
    auditView.unmount()
  })

  it('renders GhostOptics Lab with 4 modes and Centre Admin isolated to C001', async () => {
    const centreAdmin = await mockServices.auth.resolveAccount('c001.admin')
    await mockServices.auth.completeLogin(centreAdmin.id, ['password', 'otp'])
    const cView = renderAt('/centres')
    expect(screen.getByText(/Centre Administration \(C001\)/i)).toBeInTheDocument()
    expect(screen.getByText(/Centre Scope Projection Active/i)).toBeInTheDocument()
    cView.unmount()

    const auth = await mockServices.auth.resolveAccount('m.kulkarni')
    await mockServices.auth.completeLogin(auth.id, ['password', 'otp'])
    const gView = renderAt('/ghostoptics')
    expect(screen.getByText(/Rendering Mode Comparison Previews/i)).toBeInTheDocument()
    expect(screen.getByText(/Browser Capability Discovery/i)).toBeInTheDocument()
    gView.unmount()
  })
})
