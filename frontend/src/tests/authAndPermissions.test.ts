import { beforeEach, describe, expect, it } from 'vitest'
import { canAccessRoute, hasPermission } from '@/security/permissions/registry'
import { mockServices } from '@/services/mock/mockServices'
import { useAegisStore } from '@/stores/aegisStore'

describe('Authentication, OTP, and Role/Scope Isolation', () => {
  beforeEach(() => {
    useAegisStore.getState().resetDemoState()
    useAegisStore.getState().setMockLatencyMs(0)
  })

  it('resolves synthetic account and locks after 5 failed credential attempts', async () => {
    const user = await mockServices.auth.resolveAccount('m.kulkarni')
    expect(user.role).toBe('exam_authority')

    for (let i = 0; i < 4; i += 1) {
      const res = await mockServices.auth.validateCredential(user.id, 'wrong')
      expect(res.ok).toBe(false)
    }
    const fifth = await mockServices.auth.validateCredential(user.id, 'wrong')
    expect(fifth.remainingAttempts).toBe(0)

    await expect(mockServices.auth.resolveAccount('m.kulkarni')).rejects.toThrow(/locked/i)
  })

  it('enforces OTP retry limits and validates correct demonstration code', async () => {
    const ch = await mockServices.otp.issueOtp('m.kulkarni@aegis-demo.local')
    const bad1 = await mockServices.otp.verifyOtp(ch.challengeId, '000000')
    expect(bad1.ok).toBe(false)
    expect(bad1.attemptsRemaining).toBe(2)

    const good = await mockServices.otp.verifyOtp(ch.challengeId, ch.demoCode)
    expect(good.ok).toBe(true)
  })

  it('enforces centralized six-role and capability boundaries and blocks discontinued routes', () => {
    expect(canAccessRoute('paper_setter', '/setter')).toBe(true)
    expect(canAccessRoute('paper_setter', '/command')).toBe(false)
    expect(canAccessRoute('security_ops', '/security-ops')).toBe(true)
    expect(canAccessRoute('security_ops', '/student/exam')).toBe(false)
    expect(canAccessRoute('security_ops', '/invigilator')).toBe(false)
    expect(hasPermission('super_admin', 'paper:generate')).toBe(false)
    expect(hasPermission('security_ops', 'trustee:approve')).toBe(false)
    expect(hasPermission('security_ops', 'release:execute')).toBe(false)
  })

  it('isolates centre_admin to assigned centre and strips assignedPaperIds', async () => {
    const user = await mockServices.auth.resolveAccount('c001.admin')
    const session = await mockServices.auth.completeLogin(user.id, ['password', 'otp'])

    const centres = await mockServices.centres.listCentres(session)
    expect(centres).toHaveLength(1)
    expect(centres[0].centreId).toBe('C001')
    expect(centres[0].assignedPaperIds).toEqual([])
  })

  it('isolates paper_setter to own questions and rejects unauthorized role actions', async () => {
    const setter = await mockServices.auth.resolveAccount('r.iyer')
    const setterSession = await mockServices.auth.completeLogin(setter.id, ['password', 'otp'])

    const ownQuestions = await mockServices.generation.getQuestions(setterSession)
    expect(ownQuestions.length).toBeGreaterThan(0)
    expect(ownQuestions.every((q) => q.setterId === setter.assignedSetterId)).toBe(true)

    await expect(mockServices.users.updateUserRole(setterSession, setter.id, 'super_admin')).rejects.toThrow(
      /Access denied/i
    )
  })
})
