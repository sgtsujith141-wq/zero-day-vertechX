import { FlaskConical, Play, RotateCcw, UserCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { EnforcementNotice } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Drawer } from '@/components/ui/Drawer'
import { getLandingRoute, ROLE_REGISTRY } from '@/security/permissions/registry'
import { getServices } from '@/services/factory'
import { clearMockOtpChallenges } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'
import type { AuthUser } from '@/types/generated/contracts'

export function DemoControlDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate()
  const users = useAegisStore((s) => s.users)
  const resetDemoState = useAegisStore((s) => s.resetDemoState)
  const pushToast = useAegisStore((s) => s.pushToast)
  const mockLatencyMs = useAegisStore((s) => s.mockLatencyMs)
  const setMockLatencyMs = useAegisStore((s) => s.setMockLatencyMs)

  async function impersonateDemoUser(user: AuthUser, targetRoute?: string) {
    const session = await getServices().auth.completeLogin(user.id, user.authPolicy.requiredFactors)
    pushToast({
      title: `Demo Session: ${user.displayName}`,
      description: `Role: ${ROLE_REGISTRY[user.role].label}`,
      tone: 'info',
    })
    navigate(targetRoute ?? getLandingRoute(session.user.role))
    onClose()
  }

  async function triggerScenario(name: string, fn: () => Promise<void>) {
    try {
      await fn()
      pushToast({ title: `Scenario executed: ${name}`, tone: 'success' })
    } catch (err) {
      pushToast({
        title: `Scenario result (${name})`,
        description: err instanceof Error ? err.message : 'Action rejected',
        tone: 'warning',
      })
    }
  }

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title="Development Demonstration Control Panel"
      subtitle="Synthetic accounts, 18 demonstration scenarios, and state reset. Disabled in production."
    >
      <div className="space-y-5">
        <EnforcementNotice
          title="Development Only"
          description="Quick-switch shortcuts bypass multi-factor login strictly for hackathon demonstration. Use the Login Portal to test full OTP/Biometric/Aadhaar policies."
        />

        <div className="flex items-center justify-between rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 text-xs">
          <div>
            <p className="font-semibold text-[var(--aegis-text-primary)]">Mock Network Latency</p>
            <p className="text-[11px] text-[var(--aegis-text-muted)]">Current: {mockLatencyMs}ms</p>
          </div>
          <div className="flex items-center gap-1.5">
            {[0, 100, 350].map((ms) => (
              <Button
                key={ms}
                size="xs"
                variant={mockLatencyMs === ms ? 'primary' : 'outline'}
                onClick={() => setMockLatencyMs(ms)}
              >
                {ms}ms
              </Button>
            ))}
          </div>
        </div>

        {/* Reset */}
        <Button
          variant="danger"
          size="sm"
          className="w-full"
          onClick={() => {
            clearMockOtpChallenges()
            resetDemoState()
            pushToast({ title: 'Synthetic state restored to initial seed', tone: 'info' })
            navigate('/login')
            onClose()
          }}
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset All Synthetic State & Sign Out
        </Button>

        {/* Scenarios */}
        <div className="space-y-2">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--aegis-text-secondary)]">
            <FlaskConical className="h-3.5 w-3.5 text-[#2DD4BF]" />
            Connected Workflow Scenarios
          </h3>

          <div className="grid gap-1.5">
            <Button
              size="xs"
              variant="outline"
              className="justify-start"
              onClick={() =>
                triggerScenario('Unauthorized Route Access (Student -> /command)', async () => {
                  const student = users.find((u) => u.role === 'student')!
                  await impersonateDemoUser(student, '/command')
                })
              }
            >
              <Play className="h-3 w-3 text-[#F59E0B]" />
              4. Test Unauthorized Route (Student → /command)
            </Button>

            <Button
              size="xs"
              variant="outline"
              className="justify-start"
              onClick={() =>
                triggerScenario('Fairness Failure Simulation', async () => {
                  const auth = users.find((u) => u.role === 'exam_authority')!
                  const sess = await getServices().auth.completeLogin(auth.id, auth.authPolicy.requiredFactors)
                  await getServices().generation.runGeneration(sess, true)
                  navigate('/fairness')
                  onClose()
                })
              }
            >
              <Play className="h-3 w-3 text-[#EF4444]" />
              6. Trigger GhostForge Fairness Failure (Spread 0.68 &gt; 0.50)
            </Button>

            <Button
              size="xs"
              variant="outline"
              className="justify-start"
              onClick={() =>
                triggerScenario('Successful Fairness Verification', async () => {
                  const auth = users.find((u) => u.role === 'exam_authority')!
                  const sess = await getServices().auth.completeLogin(auth.id, auth.authPolicy.requiredFactors)
                  await getServices().generation.runGeneration(sess, false)
                  navigate('/fairness')
                  onClose()
                })
              }
            >
              <Play className="h-3 w-3 text-[#22C55E]" />
              7. Run GhostForge Fairness Pass (Spread 0.31 ≤ 0.50)
            </Button>

            <Button
              size="xs"
              variant="outline"
              className="justify-start"
              onClick={() =>
                triggerScenario('Premature Release Rejection', async () => {
                  const auth = users.find((u) => u.role === 'exam_authority')!
                  const sess = await getServices().auth.completeLogin(auth.id, auth.authPolicy.requiredFactors)
                  await getServices().release.setScheduledReleaseTime(
                    sess,
                    new Date(Date.now() + 3600_000).toISOString()
                  )
                  navigate('/release')
                  onClose()
                })
              }
            >
              <Play className="h-3 w-3 text-[#F59E0B]" />
              9. Set Future Release Window (Premature Rejection Test)
            </Button>

            <Button
              size="xs"
              variant="outline"
              className="justify-start"
              onClick={() =>
                triggerScenario('Suspend Student Session + Propagate Incident', async () => {
                  const invig = users.find((u) => u.role === 'invigilator')!
                  const sess = await getServices().auth.completeLogin(invig.id, invig.authPolicy.requiredFactors)
                  await getServices().exam.suspendSession(
                    sess,
                    'SES-C001-001',
                    'Demo scenario: suspected external phone near terminal TERM-C001-01.'
                  )
                  navigate('/invigilator')
                  onClose()
                })
              }
            >
              <Play className="h-3 w-3 text-[#EF4444]" />
              13–14. Suspend Student Session (GhostKill + GhostSignal)
            </Button>
          </div>
        </div>

        {/* Role Quick Switch */}
        <div className="space-y-2">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--aegis-text-secondary)]">
            <UserCheck className="h-3.5 w-3.5 text-[#38BDF8]" />
            Switch Active Synthetic Role ({users.length} accounts)
          </h3>
          <div className="space-y-1.5">
            {users.map((u) => (
              <div
                key={u.id}
                className="flex items-center justify-between rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-[var(--aegis-text-primary)]">
                    {u.displayName}
                  </p>
                  <p className="font-mono-tech text-[10px] text-[var(--aegis-text-muted)]">
                    {u.username}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone="neutral">{ROLE_REGISTRY[u.role].shortLabel}</Badge>
                  <Button size="xs" variant="secondary" onClick={() => impersonateDemoUser(u)}>
                    Enter
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </Drawer>
  )
}
