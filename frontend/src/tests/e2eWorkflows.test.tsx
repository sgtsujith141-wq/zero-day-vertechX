import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { AppRouter } from '@/app/router/AppRouter'
import { DEMO_USERS, SEED_QUESTIONS } from '@/mocks/fixtures/seedData'
import {
  canAccessRoute,
  getLandingRoute,
  ORDINARY_PORTAL_ROLES,
} from '@/security/permissions/registry'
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

describe('Six-Workspace Authentication, OTP Expiry & Route Boundaries', () => {
  beforeEach(() => {
    clearMockOtpChallenges()
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
  })

  it('exposes exactly 6 ordinary portal roles and authenticates all demo accounts including 5 trustees and Candidate', async () => {
    expect(ORDINARY_PORTAL_ROLES).toHaveLength(6)
    expect(DEMO_USERS.length).toBe(12)
    expect(DEMO_USERS.filter((u) => u.role === 'trustee')).toHaveLength(5)
    expect(DEMO_USERS.filter((u) => u.role === 'security_ops')).toHaveLength(1)
    expect(DEMO_USERS.filter((u) => u.role === 'candidate')).toHaveLength(1)

    for (const demoUser of DEMO_USERS) {
      const resolved = await mockServices.auth.resolveAccount(demoUser.username)
      expect(resolved.role).toBe(demoUser.role)
      const secret = demoUser.role === 'candidate' ? '4829' : 'aegis-demo'
      const cred = await mockServices.auth.validateCredential(resolved.id, secret)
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

  it('rejects role-mismatch credential attempts in LoginPortalPage without granting selected role', async () => {
    renderAt('/login')
    expect(screen.getByText(/SELECT YOUR USER TYPE/i)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Continue as Central Authority/i }))

    const identifierInput = screen.getByPlaceholderText('m.kulkarni')
    fireEvent.change(identifierInput, { target: { value: 'r.iyer' } })
    fireEvent.click(screen.getByRole('button', { name: /Verify Credential/i }))

    await waitFor(() => {
      expect(screen.getByText(/Role mismatch rejected/i)).toBeInTheDocument()
    })
    expect(useAegisStore.getState().session).toBeNull()
  })

  it('rejects expired OTPs, invalid Aadhaar identity formats, and enforces session expiry', async () => {
    const ch = await mockServices.otp.issueOtp('m.kulkarni@aegis-demo.local')
    expireMockOtpForTest(ch.challengeId)
    const expiredRes = await mockServices.otp.verifyOtp(ch.challengeId, ch.demoCode)
    expect(expiredRes.ok).toBe(false)
    expect(expiredRes.reason).toMatch(/expired/i)

    await expect(
      mockServices.biometric.verifySimulatedAadhaar('usr-centre-01', 'REAL-1234', '123456')
    ).rejects.toThrow(/DEMO-AADHAAR-/i)

    expect(canAccessRoute('paper_setter', '/admin/users')).toBe(false)
    expect(canAccessRoute('centre_admin', '/ghosttrace')).toBe(false)
    expect(canAccessRoute('security_ops', '/student/exam')).toBe(false)
    expect(canAccessRoute('security_ops', '/invigilator')).toBe(false)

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

  it('authenticates Exam Authority through LoginPortalPage UI (identifier -> credential -> OTP -> Overview)', async () => {
    renderAt('/login')

    fireEvent.click(screen.getByRole('button', { name: /continue/i }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /verify credential/i })).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /verify credential/i }))

    await waitFor(() => {
      expect(screen.getByText(/Development-only OTP:/i)).toBeInTheDocument()
    })
    const otpCode = screen.getByText(/^\d{6}$/).textContent ?? ''
    fireEvent.change(screen.getByPlaceholderText(/Enter 6-digit OTP/i), {
      target: { value: otpCode },
    })
    fireEvent.click(screen.getByRole('button', { name: /verify otp/i }))

    await waitFor(() => {
      expect(screen.getByText(/Release Evidence Pipeline/i)).toBeInTheDocument()
    })
  })

  it('blocks Paper Setter from accessing /command via RouteGuard UI and renders UnauthorizedPage', async () => {
    const setter = await mockServices.auth.resolveAccount('r.iyer')
    await mockServices.auth.completeLogin(setter.id, ['password', 'otp'])

    renderAt('/command')
    expect(screen.getByText(/Access Denied — Least-Privilege Boundary/i)).toBeInTheDocument()
  })

  it('executes Centre Admin manual incident report -> Security Operations overview, GhostTrace & Audit propagation', async () => {
    const centreAdmin = await mockServices.auth.resolveAccount('c001.admin')
    const centreSession = await mockServices.auth.completeLogin(centreAdmin.id, ['password', 'otp'])

    const created = await mockServices.incidents.reportIncident(centreSession, {
      centreId: 'C001',
      hallId: 'HALL-A',
      terminalId: 'TERM-C001-01',
      sessionId: 'SES-C001-001',
      eventType: 'unauthorized_application',
      detectionMethod: 'invigilator_report',
      availableEvidence: 'Manual centre incident report escalated to Security Operations.',
    })
    expect(created.incidentId).toBeTruthy()

    const secops = await mockServices.auth.resolveAccount('sec.ops')
    const secopsSession = await mockServices.auth.completeLogin(secops.id, ['password', 'otp'])

    const secOpsView = renderAt('/investigator')
    expect(screen.getByText(/Investigator Operations Overview/i)).toBeInTheDocument()
    expect(screen.getAllByText('Evidence Vault').length).toBeGreaterThan(0)
    expect(screen.getAllByText('GhostBrain').length).toBeGreaterThan(0)
    expect(screen.getAllByText('GhostResponse').length).toBeGreaterThan(0)
    secOpsView.unmount()

    const incView = renderAt('/incidents')
    expect(screen.getByText(/GhostSignal Incident Operations/i)).toBeInTheDocument()
    incView.unmount()

    const cand = await mockServices.auth.resolveAccount('CAND-2026-0042')
    await mockServices.auth.completeLogin(cand.id, ['pin'])
    const candView = renderAt('/candidate/instructions')
    expect(screen.getByText(/Authoritative Duration/i)).toBeInTheDocument()
    candView.unmount()

    // Re-authenticate as Investigator before verifying /ghosttrace and running forensic flow
    await mockServices.auth.completeLogin(secops.id, ['password', 'otp'])

    const traceView = renderAt('/ghosttrace')
    expect(screen.getByText(/GhostTrace Forensic Intelligence/i)).toBeInTheDocument()
    await mockServices.forensic.submitLeakInvestigation(secopsSession, {
      title: 'Post-incident trace',
      sourceDocumentName: 'trace.txt',
      rawText: SEED_QUESTIONS.slice(0, 20).map((q) => q.stem).join('\n'),
      isSimulatedExtraction: true,
    })
    traceView.unmount()

    const auditView = renderAt('/audit')
    expect(screen.getByText(/Security Audit Trail/i)).toBeInTheDocument()
    expect(useAegisStore.getState().auditEvents.some((e) => e.action === 'leak_investigated')).toBe(true)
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
