import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { AppRouter } from '@/app/router/AppRouter'
import { GhostOpticsSurface } from '@/components/security/GhostOpticsSurface'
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

describe('Phase 4 Refinements: Role Isolation, ExamLayout, Full-Screen Lockdown & GhostOptics', () => {
  beforeEach(() => {
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
  })

  it('clears previous-role notifications, toasts, and operatorToken on logout and role switch', async () => {
    const ops = await mockServices.auth.resolveAccount('ops.telemetry')
    const opsSession = await mockServices.auth.completeLogin(ops.id, ['password'])
    useAegisStore.getState().setOperatorToken('secret-local-op-token')
    useAegisStore.getState().pushToast({ title: 'Ops Diagnostic', tone: 'info' })

    expect(useAegisStore.getState().notifications.length).toBe(1)
    expect(useAegisStore.getState().operatorToken).toBe('secret-local-op-token')

    await mockServices.auth.logout(opsSession)
    expect(useAegisStore.getState().notifications).toHaveLength(0)
    expect(useAegisStore.getState().toasts).toHaveLength(0)
    expect(useAegisStore.getState().operatorToken).toBeNull()
  })

  it('renders Student inside dedicated ExamLayout without AppShell sidebar, search, or Demo Panel', async () => {
    const student = await mockServices.auth.resolveAccount('CAND-2026-0042')
    await mockServices.auth.completeLogin(student.id, ['password', 'aadhaar_sim', 'face_sim'])

    renderAt('/student/exam')
    expect(screen.getByTestId('exam-layout')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Demo Panel/i })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Role navigation')).not.toBeInTheDocument()
  })

  it('renders full-screen GhostKill containment layout when student session is suspended', async () => {
    const student = await mockServices.auth.resolveAccount('CAND-2026-0042')
    await mockServices.auth.completeLogin(student.id, ['password', 'aadhaar_sim', 'face_sim'])
    const invig = await mockServices.auth.resolveAccount('invig.halla')
    const invigSess = await mockServices.auth.completeLogin(invig.id, ['password', 'otp'])
    await mockServices.exam.suspendSession(invigSess, 'SES-C001-001', 'Policy check')

    await mockServices.auth.completeLogin(student.id, ['password', 'aadhaar_sim', 'face_sim'])
    renderAt('/student/exam')
    expect(screen.getByTestId('ghostkill-lockdown')).toBeInTheDocument()
    expect(screen.getByText(/Concealed During Review/i)).toBeInTheDocument()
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
