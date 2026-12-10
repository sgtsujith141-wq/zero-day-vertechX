import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { AppRouter } from '@/app/router/AppRouter'
import { GhostOpticsSurface } from '@/components/security/GhostOpticsSurface'
import { FullScreenLockdown } from '@/features/student/FullScreenLockdown'
import { mockServices } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'

function renderAt(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <AppRouter />
      </MemoryRouter>
    </QueryClientProvider>
  )
}

describe('Phase 4–7 Refinements: Six-Role Isolation, GhostKill Containment & GhostOptics', () => {
  beforeEach(() => {
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
  })

  it('clears previous-role notifications, toasts, and operatorToken on logout and role switch', async () => {
    const secops = await mockServices.auth.resolveAccount('sec.ops')
    const secopsSession = await mockServices.auth.completeLogin(secops.id, ['password', 'otp'])
    useAegisStore.getState().setOperatorToken('secret-local-op-token')
    useAegisStore.getState().pushToast({ title: 'SecOps Diagnostic', tone: 'info' })

    expect(useAegisStore.getState().notifications.length).toBe(1)
    expect(useAegisStore.getState().operatorToken).toBe('secret-local-op-token')

    await mockServices.auth.logout(secopsSession)
    expect(useAegisStore.getState().notifications).toHaveLength(0)
    expect(useAegisStore.getState().toasts).toHaveLength(0)
    expect(useAegisStore.getState().operatorToken).toBeNull()
  })

  it('rejects discontinued /student/exam and /invigilator routes without exposing exam content', async () => {
    const secops = await mockServices.auth.resolveAccount('sec.ops')
    await mockServices.auth.completeLogin(secops.id, ['password', 'otp'])

    renderAt('/student/exam')
    expect(screen.getByText(/Access Denied — Least-Privilege Boundary/i)).toBeInTheDocument()

    renderAt('/invigilator')
    expect(screen.getAllByText(/Access Denied — Least-Privilege Boundary/i).length).toBeGreaterThan(0)
  })

  it('renders full-screen GhostKill confidential containment layout cleanly', () => {
    render(
      <FullScreenLockdown
        sessionRef="PAP-VIEW-2026-001"
        answeredCount={2}
        incidentId="INC-2026-0091"
        reason="Policy check"
        onRequestAssistance={() => {}}
        onSignOut={() => {}}
      />
    )
    expect(screen.getByTestId('ghostkill-lockdown')).toBeInTheDocument()
    expect(screen.getByText(/Concealed During Review/i)).toBeInTheDocument()
    expect(screen.getByText(/2 Operation\(s\) Preserved/i)).toBeInTheDocument()
  })

  it('supports parameterized GhostOpticsSurface pattern scaling and density', () => {
    render(
      <GhostOpticsSurface
        mode="spatial"
        examId="EX-DEMO2026"
        centreId="C001"
        paperId="P0002"
        sessionId="SES-C001-001"
        pageOrQuestionRef="Q0001"
        patternScale={1.25}
        lineDensity={1.2}
        watermarkOpacity={0.09}
      >
        <div>Specimen Content</div>
      </GhostOpticsSurface>
    )
    expect(screen.getByText('Specimen Content')).toBeInTheDocument()
  })
})
