import {
  computeRaschCurves,
  STUDENT_EXAM_QUESTIONS,
} from '@/mocks/fixtures/seedData'
import { hasPermission } from '@/security/permissions/registry'
import type { ServiceRegistry } from '@/services/contracts'
import { useAegisStore } from '@/stores/aegisStore'
import { toSha256Hex } from '@/types/mappers/contractMappers'
import type {
  AuthSession,
  ForensicInvestigationReport,
  OtpChallenge,
  PaperSummary,
  QuestionItem,
  SecurityIncident,
  StudentQuestionView,
  WatermarkPayload,
} from '@/types/generated/contracts'

async function delay(): Promise<void> {
  const ms = useAegisStore.getState().mockLatencyMs
  if (ms <= 0) return
  await new Promise((resolve) => setTimeout(resolve, ms))
}

function assertPerm(session: AuthSession | null, perm: Parameters<typeof hasPermission>[1]) {
  if (!session) throw new Error('Authentication required.')
  if (!hasPermission(session.user.role, perm)) {
    useAegisStore
      .getState()
      .appendAuditEvent(
        session.user.id,
        session.user.role,
        'permission_denied',
        'authorization',
        perm,
        'denied',
        `Role ${session.user.role} denied permission ${perm}.`
      )
    throw new Error(`Access denied: missing permission "${perm}".`)
  }
}

const otpChallenges = new Map<string, OtpChallenge>()

export function clearMockOtpChallenges(): void {
  otpChallenges.clear()
}

export function expireMockOtpForTest(challengeId: string): void {
  const existing = otpChallenges.get(challengeId)
  if (existing) {
    otpChallenges.set(challengeId, {
      ...existing,
      expiresAt: new Date(Date.now() - 1000).toISOString(),
    })
  }
}

export const mockServices: ServiceRegistry = {
  auth: {
    async resolveAccount(identifier) {
      await delay()
      const norm = identifier.trim().toLowerCase()
      const user = useAegisStore
        .getState()
        .users.find(
          (u) =>
            u.username.toLowerCase() === norm ||
            u.email.toLowerCase() === norm ||
            u.mobile.toLowerCase() === norm ||
            u.id.toLowerCase() === norm
        )
      if (!user) throw new Error('No synthetic account matched that identifier.')
      if (user.status === 'suspended') throw new Error('Account is suspended by an administrator.')
      if (user.status === 'locked') throw new Error('Account is locked due to repeated failed attempts.')
      return user
    },

    async validateCredential(userId, secret) {
      await delay()
      const store = useAegisStore.getState()
      const user = store.users.find((u) => u.id === userId)
      if (!user) throw new Error('Account not found.')
      const valid = secret === 'aegis-demo' || secret === 'AEGIS-DEMO-2026'
      if (!valid) {
        const nextFailed = user.failedAttempts + 1
        const locked = nextFailed >= 5
        useAegisStore.setState({
          users: store.users.map((u) =>
            u.id === userId
              ? {
                  ...u,
                  failedAttempts: nextFailed,
                  status: locked ? 'locked' : u.status,
                  lockedUntil: locked ? new Date(Date.now() + 15 * 60_000).toISOString() : undefined,
                }
              : u
          ),
        })
        store.appendAuditEvent(
          user.id,
          user.role,
          'auth_credential_failed',
          'auth',
          user.id,
          'warning',
          `Invalid credential attempt (${nextFailed}/5).`
        )
        return { ok: false, remainingAttempts: Math.max(0, 5 - nextFailed) }
      }

      useAegisStore.setState({
        users: store.users.map((u) => (u.id === userId ? { ...u, failedAttempts: 0 } : u)),
      })
      return { ok: true, remainingAttempts: 5 }
    },

    async completeLogin(userId, verifiedFactors) {
      await delay()
      const store = useAegisStore.getState()
      const user = store.users.find((u) => u.id === userId)
      if (!user) throw new Error('Account not found.')
      if (user.status === 'suspended') {
        throw new Error('Account is suspended by an administrator.')
      }
      if (user.status === 'locked' && !verifiedFactors.includes('recovery_code')) {
        throw new Error('Account is locked; complete account recovery first.')
      }
      const now = new Date()
      const expires = new Date(now.getTime() + user.authPolicy.sessionTtlMinutes * 60_000)
      const updatedUser = {
        ...user,
        status: 'active' as const,
        lastLoginAt: now.toISOString(),
        failedAttempts: 0,
        lockedUntil: undefined,
      }
      useAegisStore.setState({
        users: store.users.map((u) => (u.id === userId ? updatedUser : u)),
      })
      const session: AuthSession = {
        sessionId: `SESS-${Math.random().toString(36).slice(2, 10).toUpperCase()}`,
        user: updatedUser,
        issuedAt: now.toISOString(),
        expiresAt: expires.toISOString(),
        verifiedFactors,
        isSimulated: true,
      }
      store.setSession(session)
      store.appendAuditEvent(
        user.id,
        user.role,
        'auth_session_created',
        'session',
        session.sessionId,
        'success',
        `Authenticated via [${verifiedFactors.join(', ')}].`
      )
      return session
    },

    async reauthenticate(session, secret) {
      await delay()
      const res = await this.validateCredential(session.user.id, secret)
      if (!res.ok) throw new Error('Reauthentication failed: invalid synthetic credential.')
      const updated: AuthSession = {
        ...session,
        reauthenticatedAt: new Date().toISOString(),
      }
      useAegisStore.getState().setSession(updated)
      useAegisStore
        .getState()
        .appendAuditEvent(
          session.user.id,
          session.user.role,
          'auth_reauthenticated',
          'session',
          session.sessionId,
          'success',
          'Elevated action reauthentication verified.'
        )
      return updated
    },

    async logout(session) {
      await delay()
      if (session) {
        useAegisStore
          .getState()
          .appendAuditEvent(
            session.user.id,
            session.user.role,
            'auth_logout',
            'session',
            session.sessionId,
            'success',
            'User signed out cleanly.'
          )
      }
      useAegisStore.getState().setSession(null)
    },
  },

  otp: {
    async issueOtp(identifier) {
      await delay()
      const now = Date.now()
      const demoCode = String(Math.floor(100000 + Math.random() * 899999))
      const challenge: OtpChallenge = {
        challengeId: `OTP-${Math.random().toString(36).slice(2, 8).toUpperCase()}`,
        identifier,
        maskedDestination: identifier.includes('@')
          ? identifier.replace(/(.{2}).+(@.+)/, '$1***$2')
          : '+91-*****-001XX',
        demoCode,
        expiresAt: new Date(now + 120_000).toISOString(),
        resendAvailableAt: new Date(now + 20_000).toISOString(),
        attemptsRemaining: 3,
        verified: false,
      }
      otpChallenges.set(challenge.challengeId, challenge)
      return challenge
    },

    async verifyOtp(challengeId, code) {
      await delay()
      const challenge = otpChallenges.get(challengeId)
      if (!challenge) {
        return { ok: false, reason: 'OTP challenge not found.', attemptsRemaining: 0 }
      }
      if (Date.now() > new Date(challenge.expiresAt).getTime()) {
        return { ok: false, reason: 'OTP has expired. Request a new code.', attemptsRemaining: 0 }
      }
      if (challenge.attemptsRemaining <= 0) {
        return { ok: false, reason: 'Maximum OTP attempts exceeded.', attemptsRemaining: 0 }
      }
      if (code.trim() !== challenge.demoCode) {
        const remaining = challenge.attemptsRemaining - 1
        otpChallenges.set(challengeId, { ...challenge, attemptsRemaining: remaining })
        return {
          ok: false,
          reason: `Incorrect OTP code. ${remaining} attempt(s) remaining.`,
          attemptsRemaining: remaining,
        }
      }
      otpChallenges.set(challengeId, { ...challenge, verified: true })
      return { ok: true, attemptsRemaining: challenge.attemptsRemaining }
    },
  },

  biometric: {
    async verifySimulatedFace(_userId, simulateFailure = false) {
      await delay()
      if (simulateFailure) {
        return {
          ok: false,
          confidence: 0.41,
          note: 'Simulated liveness/match check did not meet threshold (demo failure).',
          isSimulated: true,
        }
      }
      return {
        ok: true,
        confidence: 0.96,
        note: 'Simulated identity match passed (no camera frames uploaded or stored).',
        isSimulated: true,
      }
    },

    async verifySimulatedFingerprint(_userId, simulateFailure = false) {
      await delay()
      if (simulateFailure) {
        return {
          ok: false,
          sensorNote: 'Simulated fingerprint sensor mismatch. Retry or use alternative factor.',
          isSimulated: true,
        }
      }
      return {
        ok: true,
        sensorNote: 'Deterministic mock fingerprint verification succeeded.',
        isSimulated: true,
      }
    },

    async verifySimulatedAadhaar(_userId, syntheticRef, otpCode) {
      await delay()
      if (!syntheticRef.startsWith('DEMO-AADHAAR-')) {
        throw new Error('Only synthetic DEMO-AADHAAR-* references are permitted.')
      }
      if (otpCode.trim().length !== 6) {
        throw new Error('Enter the 6-digit demonstration OTP.')
      }
      return {
        ok: true,
        maskedRef: `DEMO-XXXX-${syntheticRef.slice(-4)}`,
        note: 'Simulated identity reference confirmed (no UIDAI connectivity).',
        isSimulated: true,
      }
    },
  },

  generation: {
    async getQuestions(session) {
      await delay()
      if (session.user.role === 'paper_setter') {
        assertPerm(session, 'question:read_own')
        const setterKey = session.user.assignedSetterId ?? session.user.id
        return useAegisStore.getState().questions.filter((q) => q.setterId === setterKey)
      }
      assertPerm(session, 'paper:read_summary')
      return useAegisStore.getState().questions
    },

    async createQuestion(session, input) {
      await delay()
      assertPerm(session, 'question:create_own')
      const store = useAegisStore.getState()
      const topic = store.topicRequirements.find((t) => t.topicId === input.topicId)
      const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z')
      const nextNum = store.questions.length + 1
      const id = `Q${String(nextNum).padStart(4, '0')}`
      const setterId = session.user.assignedSetterId ?? 'S01'
      const created: QuestionItem = {
        id,
        examId: store.examConfig.examId,
        topicId: input.topicId,
        topicName: topic?.topicName ?? input.topicId,
        setterId,
        setterName: session.user.displayName,
        stem: input.stem,
        options: input.options,
        correctOptionIndex: input.correctOptionIndex,
        difficultyB: input.difficultyB,
        status: 'draft',
        createdAt: now,
        updatedAt: now,
        fingerprintHash: toSha256Hex(`${id}:${input.stem}`),
      }
      useAegisStore.setState({ questions: [created, ...store.questions] })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'question_bank_loaded',
        'question',
        created.id,
        'success',
        `Created synthetic draft question ${created.id} in ${created.topicId}.`
      )
      return created
    },

    async submitQuestionForReview(session, questionId) {
      await delay()
      assertPerm(session, 'question:submit_own')
      const store = useAegisStore.getState()
      const target = store.questions.find((q) => q.id === questionId)
      if (!target) throw new Error('Question not found.')
      const setterKey = session.user.assignedSetterId ?? session.user.id
      if (target.setterId !== setterKey) {
        throw new Error('Ownership violation: cannot submit another setter’s question.')
      }
      const updated: QuestionItem = {
        ...target,
        status: 'submitted',
        updatedAt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
      }
      useAegisStore.setState({
        questions: store.questions.map((q) => (q.id === questionId ? updated : q)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'question_bank_loaded',
        'question',
        questionId,
        'success',
        `Question ${questionId} submitted for editorial & Rasch calibration review.`
      )
      return updated
    },

    async runGeneration(session, simulateFairnessFailure = false) {
      await delay()
      assertPerm(session, 'paper:generate')
      const store = useAegisStore.getState()
      const spread = simulateFairnessFailure ? 0.68 : 0.35
      const updatedPapers: PaperSummary[] = store.papers.map((p, idx) => ({
        ...p,
        expectedScoreSpread:
          simulateFairnessFailure && idx < 4 ? 0.68 : Number((0.22 + (idx % 9) * 0.01).toFixed(3)),
        constraintCompliant: !(simulateFairnessFailure && idx < 4),
      }))
      const updatedFairness = {
        ...store.fairnessReport,
        reportId: `FR-${String(Date.now()).slice(-4)}`,
        generatedAt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        observedMaxSpread: spread,
        passed: spread <= store.fairnessReport.maxPermittedSpread,
        curves: computeRaschCurves(spread),
        outlierPaperIds: simulateFairnessFailure ? ['P0001', 'P0002', 'P0003', 'P0004'] : ['P0047'],
        constraintViolations: simulateFairnessFailure
          ? [
              {
                paperId: 'P0001',
                rule: 'RASCH_SPREAD_LIMIT',
                detail: 'Expected-score spread 0.68 exceeds maximum permitted 0.50.',
                severity: 'critical' as const,
              },
            ]
          : [],
      }
      useAegisStore.setState({ papers: updatedPapers, fairnessReport: updatedFairness })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'fairness_verified',
        'exam',
        store.examConfig.examId,
        updatedFairness.passed ? 'success' : 'warning',
        `GhostForge run completed (spread ${spread.toFixed(2)}, passed=${updatedFairness.passed}).`
      )
      return { papers: updatedPapers, fairness: updatedFairness }
    },

    async getPapers(session) {
      await delay()
      assertPerm(session, 'paper:read_summary')
      return useAegisStore.getState().papers
    },
  },

  fairness: {
    async getFairnessReport(session) {
      await delay()
      assertPerm(session, 'fairness:read')
      return useAegisStore.getState().fairnessReport
    },
  },

  centres: {
    async listCentres(session) {
      await delay()
      const store = useAegisStore.getState()
      if (session.user.role === 'centre_admin') {
        assertPerm(session, 'centre:read_own')
        return store.centres
          .filter((c) => c.centreId === session.user.assignedCentreId)
          .map((c) => ({ ...c, assignedPaperIds: [], selectedPaperId: undefined }))
      }
      assertPerm(session, 'centre:read_all')
      return store.centres
    },

    async getCentreTerminals(session, centreId) {
      await delay()
      if (session.user.role === 'centre_admin' && session.user.assignedCentreId !== centreId) {
        throw new Error('Scope violation: cannot inspect terminals of another centre.')
      }
      return useAegisStore.getState().terminals.filter((t) => t.centreId === centreId)
    },
  },

  trustee: {
    async getReleaseState(session) {
      await delay()
      if (!hasPermission(session.user.role, 'trustee:review') && !hasPermission(session.user.role, 'release:monitor')) {
        throw new Error('Access denied: cannot view release quorum state.')
      }
      return useAegisStore.getState().releaseState
    },

    async castDecision(session, decision, comment) {
      await delay()
      assertPerm(session, 'trustee:approve')
      const store = useAegisStore.getState()
      const current = store.releaseState
      const nowIso = new Date().toISOString().replace(/\.\d+Z$/, 'Z')
      const updatedApprovals = current.approvals.map((a) =>
        a.trusteeUserId === session.user.id || a.trusteeId === session.user.assignedTrusteeNumber
          ? {
              ...a,
              decision,
              decidedAt: nowIso,
              comment,
              statementSha256: toSha256Hex(`${current.examId}:${a.trusteeId}:${decision}:${nowIso}`),
            }
          : a
      )
      const nextState = { ...current, approvals: updatedApprovals }
      useAegisStore.setState({ releaseState: nextState })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        decision === 'approve' ? 'trustee_approved' : 'trustee_rejected',
        'release',
        current.examId,
        decision === 'approve' ? 'success' : 'warning',
        `Trustee ${session.user.displayName} cast ${decision.toUpperCase()}.`
      )
      return nextState
    },
  },

  release: {
    async listPackages(session) {
      await delay()
      assertPerm(session, 'release:monitor')
      const store = useAegisStore.getState()
      if (session.user.role === 'centre_admin') {
        return store.packages.filter((p) => p.centreId === session.user.assignedCentreId)
      }
      return store.packages
    },

    async attemptOnlineRelease(session, centreId) {
      await delay()
      assertPerm(session, 'release:execute')
      const store = useAegisStore.getState()
      const rel = store.releaseState
      const approvedCount = rel.approvals.filter((a) => a.decision === 'approve').length

      if (approvedCount < rel.quorumRequired) {
        const msg = `Release blocked: insufficient trustee quorum (${approvedCount}/${rel.quorumRequired} approvals).`
        const nextRel = { ...rel, lastAttemptError: msg }
        useAegisStore.setState({ releaseState: nextRel })
        store.appendAuditEvent(
          session.user.id,
          session.user.role,
          'decrypt_rejected',
          'release',
          rel.examId,
          'denied',
          msg
        )
        return { ok: false, message: msg, releaseState: nextRel }
      }

      if (Date.now() < new Date(rel.scheduledReleaseAt).getTime()) {
        const msg = `Release blocked: scheduled release window (${new Date(rel.scheduledReleaseAt).toLocaleTimeString()}) has not been reached.`
        const nextRel = { ...rel, lastAttemptError: msg }
        useAegisStore.setState({ releaseState: nextRel })
        store.appendAuditEvent(
          session.user.id,
          session.user.role,
          'decrypt_rejected',
          'release',
          rel.examId,
          'denied',
          msg
        )
        return { ok: false, message: msg, releaseState: nextRel }
      }

      if (centreId) {
        const centre = store.centres.find((c) => c.centreId === centreId)
        if (!centre) {
          return { ok: false, message: `Invalid centre identity: ${centreId} not registered.`, releaseState: rel }
        }
        const pkg = store.packages.find((p) => p.centreId === centreId)
        if (pkg?.integrityStatus === 'corrupted') {
          return {
            ok: false,
            message: `Integrity verification failed for ${pkg.packageId} (Merkle/SHA-256 mismatch).`,
            releaseState: rel,
          }
        }
      }

      const nextRel = {
        ...rel,
        released: true,
        releasedAt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        lastAttemptError: undefined,
        releaseEvidence: {
          ...rel.releaseEvidence,
          tokensIssued: rel.releaseEvidence.tokensIssued + 1,
          decryptionUnconfirmed: rel.releaseEvidence.decryptionUnconfirmed + 1,
        },
      }
      useAegisStore.setState({ releaseState: nextRel })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'release_online',
        'release',
        centreId ?? rel.examId,
        'success',
        `Authorized mock release executed (${approvedCount}/${rel.quorumRequired} quorum satisfied).`
      )
      return { ok: true, message: 'Authorized mock release completed.', releaseState: nextRel }
    },

    async issueOfflineReleaseToken(session, centreId) {
      await delay()
      assertPerm(session, 'release:execute')
      const store = useAegisStore.getState()
      const approvedCount = store.releaseState.approvals.filter((a) => a.decision === 'approve').length
      if (approvedCount < store.releaseState.quorumRequired) {
        return { ok: false, message: `Offline token denied: quorum ${approvedCount}/${store.releaseState.quorumRequired}.` }
      }
      const token = `OFFLINE-DEMO-TOKEN-${centreId}-${Math.random().toString(36).slice(2, 8).toUpperCase()}`
      useAegisStore.setState({
        releaseState: {
          ...store.releaseState,
          offlineTokensIssued: store.releaseState.offlineTokensIssued + 1,
          releaseEvidence: {
            ...store.releaseState.releaseEvidence,
            tokensIssued: store.releaseState.releaseEvidence.tokensIssued + 1,
            decryptionUnconfirmed: store.releaseState.releaseEvidence.decryptionUnconfirmed + 1,
          },
        },
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'release_offline_token_issued',
        'centre',
        centreId,
        'success',
        `Issued offline demonstration release token for ${centreId}.`
      )
      return { ok: true, token, message: 'Offline release token generated for air-gapped centre.' }
    },

    async setScheduledReleaseTime(session, isoTime) {
      await delay()
      assertPerm(session, 'exam:configure')
      const store = useAegisStore.getState()
      const updatedConfig = { ...store.examConfig, scheduledReleaseAt: isoTime }
      useAegisStore.setState({
        examConfig: updatedConfig,
        releaseState: { ...store.releaseState, scheduledReleaseAt: isoTime },
      })
      return updatedConfig
    },
  },

  exam: {
    async getStudentSession(session) {
      await delay()
      assertPerm(session, 'exam:take')
      const found = useAegisStore
        .getState()
        .studentSessions.find((s) => s.studentUserId === session.user.id)
      if (!found) throw new Error('No examination session assigned to this candidate.')
      return found
    },

    async completeVerificationAndChecks(session, sessionId, action) {
      await delay()
      assertPerm(session, 'exam:take')
      const store = useAegisStore.getState()
      const target = store.studentSessions.find(
        (s) => s.sessionId === sessionId && s.studentUserId === session.user.id
      )
      if (!target) throw new Error('Session isolation error.')
      const updated = {
        ...target,
        identityVerified: action === 'identity' ? true : target.identityVerified,
        deviceChecked: action === 'device' ? true : target.deviceChecked,
        declarationAccepted: action === 'declaration' ? true : target.declarationAccepted,
      }
      useAegisStore.setState({
        studentSessions: store.studentSessions.map((s) => (s.sessionId === sessionId ? updated : s)),
      })
      return updated
    },

    async startExam(session, sessionId) {
      await delay()
      assertPerm(session, 'exam:take')
      const store = useAegisStore.getState()
      const target = store.studentSessions.find(
        (s) => s.sessionId === sessionId && s.studentUserId === session.user.id
      )
      if (!target) throw new Error('Session not found.')
      if (target.securityState === 'suspended') {
        throw new Error('Session is suspended and requires invigilator authorization.')
      }
      const updated = {
        ...target,
        securityState: 'active' as const,
        startedAt: target.startedAt ?? new Date().toISOString(),
      }
      useAegisStore.setState({
        studentSessions: store.studentSessions.map((s) => (s.sessionId === sessionId ? updated : s)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'exam_started',
        'session',
        sessionId,
        'success',
        'Candidate started examination.'
      )
      return updated
    },

    async getExamQuestions(session, sessionId): Promise<StudentQuestionView[]> {
      await delay()
      assertPerm(session, 'exam:take')
      const target = useAegisStore.getState().studentSessions.find((s) => s.sessionId === sessionId)
      if (!target || target.studentUserId !== session.user.id) {
        throw new Error('Access denied: candidate session mismatch.')
      }
      if (target.securityState === 'suspended' || target.securityState === 'under_review') {
        throw new Error('Exam content concealed while session is suspended/under review.')
      }
      return STUDENT_EXAM_QUESTIONS
    },

    async saveAnswer(session, sessionId, questionId, optionIndex, markForReview) {
      await delay()
      assertPerm(session, 'exam:take')
      const store = useAegisStore.getState()
      const target = store.studentSessions.find(
        (s) => s.sessionId === sessionId && s.studentUserId === session.user.id
      )
      if (!target) throw new Error('Session not found.')
      if (target.securityState === 'suspended' || target.securityState === 'submitted') {
        throw new Error(`Cannot save answer while session is ${target.securityState}.`)
      }
      const nextAnswers = { ...target.answers }
      if (optionIndex === null) {
        delete nextAnswers[questionId]
      } else {
        nextAnswers[questionId] = optionIndex
      }
      let nextMarked = target.markedForReview
      if (markForReview !== undefined) {
        nextMarked = markForReview
          ? Array.from(new Set([...target.markedForReview, questionId]))
          : target.markedForReview.filter((id) => id !== questionId)
      }
      const nextVisited = Array.from(new Set([...target.visitedQuestionIds, questionId]))
      const updated = {
        ...target,
        answers: nextAnswers,
        markedForReview: nextMarked,
        visitedQuestionIds: nextVisited,
        lastSavedAt: new Date().toISOString(),
      }
      useAegisStore.setState({
        studentSessions: store.studentSessions.map((s) => (s.sessionId === sessionId ? updated : s)),
      })
      return updated
    },

    async submitExam(session, sessionId) {
      await delay()
      assertPerm(session, 'exam:take')
      const store = useAegisStore.getState()
      const target = store.studentSessions.find(
        (s) => s.sessionId === sessionId && s.studentUserId === session.user.id
      )
      if (!target) throw new Error('Session not found.')
      const updated = {
        ...target,
        securityState: 'submitted' as const,
        submittedAt: new Date().toISOString(),
      }
      useAegisStore.setState({
        studentSessions: store.studentSessions.map((s) => (s.sessionId === sessionId ? updated : s)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'exam_submitted',
        'session',
        sessionId,
        'success',
        'Candidate submitted examination.'
      )
      return updated
    },

    async suspendSession(session, targetSessionId, reason) {
      await delay()
      assertPerm(session, 'session:suspend')
      const store = useAegisStore.getState()
      const target = store.studentSessions.find((s) => s.sessionId === targetSessionId)
      if (!target) throw new Error('Target student session not found.')
      const updated = {
        ...target,
        securityState: 'suspended' as const,
        suspensionReason: reason,
        warningCount: target.warningCount + 1,
      }
      const incidentId = `INC-2026-${String(store.incidents.length + 91).padStart(4, '0')}`
      const newIncident: SecurityIncident = {
        incidentId,
        timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        examId: target.examId,
        centreId: target.centreId,
        centreLocation: 'Bengaluru (Registered Centre Address)',
        hallId: target.hallId,
        terminalId: target.terminalId,
        sessionId: target.sessionId,
        paperId: target.paperId,
        eventType: 'unauthorized_session_attempt',
        detectionMethod: 'invigilator_report',
        confidenceStatus: 'manual_review_required',
        availableEvidence: `Session suspended by invigilator: ${reason}. Saved answers preserved (${Object.keys(target.answers).length}).`,
        externalDeviceId: 'Unavailable',
        gpsLocation: 'Unavailable',
        assignedInvestigatorId: 'usr-forensic-01',
        status: 'open',
        custodyHistory: [
          {
            timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
            actorId: session.user.id,
            actorRole: session.user.role,
            action: 'session_suspended',
            note: reason,
          },
        ],
      }
      useAegisStore.setState({
        studentSessions: store.studentSessions.map((s) => (s.sessionId === targetSessionId ? updated : s)),
        incidents: [newIncident, ...store.incidents],
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'session_suspended',
        'session',
        targetSessionId,
        'warning',
        reason
      )
      return updated
    },

    async authorizeRecovery(session, targetSessionId, note) {
      await delay()
      assertPerm(session, 'session:recover')
      const store = useAegisStore.getState()
      const target = store.studentSessions.find((s) => s.sessionId === targetSessionId)
      if (!target) throw new Error('Target student session not found.')
      if (target.securityState !== 'suspended' && target.securityState !== 'under_review') {
        throw new Error('Recovery can only be authorized for suspended or under-review sessions.')
      }
      const updated = {
        ...target,
        securityState: 'recovery_authorized' as const,
        suspensionReason: note,
      }
      useAegisStore.setState({
        studentSessions: store.studentSessions.map((s) => (s.sessionId === targetSessionId ? updated : s)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'session_recovery_authorized',
        'session',
        targetSessionId,
        'success',
        note
      )
      return updated
    },

    async resumeAfterRecovery(session, targetSessionId) {
      await delay()
      assertPerm(session, 'exam:take')
      const store = useAegisStore.getState()
      const target = store.studentSessions.find(
        (s) => s.sessionId === targetSessionId && s.studentUserId === session.user.id
      )
      if (!target) throw new Error('Session not found.')
      if (target.securityState !== 'recovery_authorized') {
        throw new Error('Cannot resume: invigilator recovery authorization is required.')
      }
      const updated = {
        ...target,
        securityState: 'resumed' as const,
        suspensionReason: undefined,
      }
      useAegisStore.setState({
        studentSessions: store.studentSessions.map((s) => (s.sessionId === targetSessionId ? updated : s)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'session_resumed',
        'session',
        targetSessionId,
        'success',
        'Candidate resumed examination with preserved answers.'
      )
      return updated
    },
  },

  incidents: {
    async listIncidents(session) {
      await delay()
      const store = useAegisStore.getState()
      if (hasPermission(session.user.role, 'incident:read_all')) {
        return store.incidents
      }
      assertPerm(session, 'incident:read_centre')
      return store.incidents.filter((i) => i.centreId === session.user.assignedCentreId)
    },

    async reportIncident(session, input) {
      await delay()
      if (!hasPermission(session.user.role, 'incident:create') && session.user.role !== 'student') {
        throw new Error('Access denied: cannot report incident.')
      }
      const store = useAegisStore.getState()
      const incidentId = `INC-2026-${String(store.incidents.length + 91).padStart(4, '0')}`
      const created: SecurityIncident = {
        incidentId,
        timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        examId: store.examConfig.examId,
        centreId: input.centreId,
        centreLocation: 'Bengaluru (Registered Centre Address)',
        hallId: input.hallId,
        terminalId: input.terminalId,
        sessionId: input.sessionId,
        eventType: input.eventType,
        detectionMethod: input.detectionMethod,
        confidenceStatus: 'unverified_signal',
        availableEvidence: input.availableEvidence,
        externalDeviceId: 'Unavailable',
        gpsLocation: 'Unavailable',
        assignedInvestigatorId: 'usr-forensic-01',
        status: 'open',
        custodyHistory: [
          {
            timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
            actorId: session.user.id,
            actorRole: session.user.role,
            action: 'incident_reported',
            note: input.availableEvidence,
          },
        ],
      }
      useAegisStore.setState({ incidents: [created, ...store.incidents] })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'incident_reported',
        'incident',
        incidentId,
        'warning',
        input.eventType
      )
      return created
    },

    async updateIncidentStatus(session, incidentId, status, note) {
      await delay()
      assertPerm(session, 'incident:manage')
      const store = useAegisStore.getState()
      const target = store.incidents.find((i) => i.incidentId === incidentId)
      if (!target) throw new Error('Incident not found.')
      const updated: SecurityIncident = {
        ...target,
        status,
        resolutionNotes: status === 'resolved' ? note : target.resolutionNotes,
        custodyHistory: [
          ...target.custodyHistory,
          {
            timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
            actorId: session.user.id,
            actorRole: session.user.role,
            action: `status_${status}`,
            note,
          },
        ],
      }
      useAegisStore.setState({
        incidents: store.incidents.map((i) => (i.incidentId === incidentId ? updated : i)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'incident_updated',
        'incident',
        incidentId,
        'success',
        `Status -> ${status}`
      )
      return updated
    },
  },

  forensic: {
    async listInvestigations(session) {
      await delay()
      assertPerm(session, 'forensic:investigate')
      return useAegisStore.getState().forensicReports
    },

    async submitLeakInvestigation(session, input) {
      await delay()
      assertPerm(session, 'forensic:investigate')
      const lines = input.rawText
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean)
      if (lines.length < 20 || lines.length > 90) {
        throw new Error(`GhostTrace requires 20 to 90 leaked items for attribution (received ${lines.length}).`)
      }

      const store = useAegisStore.getState()
      const items = lines.map((line, idx) => {
        const lower = line.toLowerCase()
        const exact = store.questions.find((q) => q.stem.toLowerCase() === lower)
        if (exact) {
          return {
            itemIndex: idx + 1,
            extractedText: line,
            matchedQuestionId: exact.id,
            matchType: 'exact' as const,
            similarityScore: 0.99,
            estimatedWordEditFraction: null,
          }
        }
        const partial = store.questions.find((q) =>
          lower.includes(q.stem.slice(0, 24).toLowerCase())
        )
        if (partial) {
          return {
            itemIndex: idx + 1,
            extractedText: line,
            matchedQuestionId: partial.id,
            matchType: 'edited' as const,
            similarityScore: 0.82,
            estimatedWordEditFraction: 0.08,
          }
        }
        return {
          itemIndex: idx + 1,
          extractedText: line,
          matchType: idx % 7 === 0 ? ('decoy' as const) : ('unmatched' as const),
          similarityScore: idx % 7 === 0 ? 0.12 : 0.08,
          estimatedWordEditFraction: null,
        }
      })

      const matchedCount = items.filter((i) => i.matchType === 'exact' || i.matchType === 'edited').length
      const decoyCount = items.filter((i) => i.matchType === 'decoy').length
      const nextIdx = store.forensicReports.length + 1
      const reportId = `LR-${String(nextIdx).padStart(4, '0')}`
      const leakId = `LK-${String(nextIdx).padStart(4, '0')}`

      const report: ForensicInvestigationReport = {
        investigationId: reportId,
        leakId,
        title: input.title,
        createdAt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        sourceDocumentName: input.sourceDocumentName,
        isSimulatedExtraction: input.isSimulatedExtraction,
        extractedCount: lines.length,
        items,
        sourceClassification: matchedCount >= 12 ? 'single_paper' : 'inconclusive',
        paperHypotheses: [
          {
            paperId: 'P0002',
            centreIds: ['C001'],
            posteriorProbability: matchedCount >= 12 ? 0.78 : 0.34,
            credibleInterval: matchedCount >= 12 ? [0.65, 0.88] : [0.18, 0.51],
            matchedCount,
            uniqueEvidenceCount: Math.max(1, Math.floor(matchedCount * 0.3)),
          },
          {
            paperId: 'P0008',
            centreIds: ['C003'],
            posteriorProbability: 0.14,
            credibleInterval: [0.06, 0.24],
            matchedCount: Math.max(1, Math.floor(matchedCount * 0.45)),
            uniqueEvidenceCount: 0,
          },
        ],
        setterHypotheses: [
          {
            setterId: 'S01',
            setterName: 'Prof. Raghav Iyer (S01)',
            posteriorProbability: 0.08,
            matchedQuestionCount: matchedCount,
          },
        ],
        overallConfidence: matchedCount >= 12 ? 0.84 : 0.42,
        estimatedDecoyFraction: Number((decoyCount / lines.length).toFixed(2)),
        evidenceLimitations: [
          'Attribution is probabilistic and does NOT prove individual culpability.',
          input.isSimulatedExtraction
            ? 'Document extraction was simulated for demonstration.'
            : 'Plaintext submission analyzed against synthetic bank.',
        ],
        evidenceHash: toSha256Hex(`${reportId}:${leakId}:${lines.length}`),
        exposedCentreIds: matchedCount >= 12 ? ['C001', 'C003'] : [],
        status: 'completed',
        graph: {
          nodes: [
            { id: 'n-leak', type: 'leak_submission', label: leakId, subtitle: `${lines.length} items`, relationshipKind: 'established', x: 60, y: 170 },
            { id: 'n-q', type: 'question', label: `${matchedCount} Matched Items`, subtitle: 'Bank correlation', relationshipKind: 'established', x: 310, y: 170 },
            { id: 'n-p1', type: 'selected_paper', label: 'P0002', subtitle: `Posterior ${matchedCount >= 12 ? '0.78' : '0.34'}`, relationshipKind: 'probabilistic', x: 560, y: 90 },
            { id: 'n-c1', type: 'centre', label: 'C001', subtitle: 'Potential exposure', relationshipKind: 'probabilistic', x: 800, y: 90 },
            { id: 'n-s1', type: 'setter', label: 'S01 (Prof. R. Iyer)', subtitle: 'Setter memory (0.08)', relationshipKind: 'probabilistic', x: 560, y: 260 },
          ],
          edges: [
            { id: 'e1', source: 'n-leak', target: 'n-q', label: 'Extracted', relationshipKind: 'established' },
            { id: 'e2', source: 'n-q', target: 'n-p1', label: 'Posterior Hypothesis', relationshipKind: 'probabilistic' },
            { id: 'e3', source: 'n-p1', target: 'n-c1', label: 'Assigned Centre', relationshipKind: 'established' },
            { id: 'e4', source: 'n-q', target: 'n-s1', label: 'Memory Hypothesis', relationshipKind: 'probabilistic' },
          ],
        },
      }
      useAegisStore.setState({ forensicReports: [report, ...store.forensicReports] })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'leak_investigated',
        'investigation',
        reportId,
        'success',
        `Analyzed ${lines.length} items for ${leakId}.`
      )
      return report
    },

    async markNeedsReview(session, investigationId) {
      await delay()
      assertPerm(session, 'forensic:investigate')
      const store = useAegisStore.getState()
      const target = store.forensicReports.find((r) => r.investigationId === investigationId)
      if (!target) throw new Error('Investigation not found.')
      const updated = { ...target, status: 'needs_review' as const }
      useAegisStore.setState({
        forensicReports: store.forensicReports.map((r) =>
          r.investigationId === investigationId ? updated : r
        ),
      })
      return updated
    },
  },

  users: {
    async listUsers(session) {
      await delay()
      assertPerm(session, 'users:read')
      return useAegisStore.getState().users
    },

    async updateUserRole(session, userId, role) {
      await delay()
      assertPerm(session, 'roles:assign')
      const store = useAegisStore.getState()
      const target = store.users.find((u) => u.id === userId)
      if (!target) throw new Error('User not found.')
      const updated = { ...target, role }
      useAegisStore.setState({
        users: store.users.map((u) => (u.id === userId ? updated : u)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'user_role_updated',
        'user',
        userId,
        'success',
        `Role changed to ${role} (effective next session).`
      )
      return updated
    },

    async toggleUserStatus(session, userId, status) {
      await delay()
      assertPerm(session, 'users:manage')
      const store = useAegisStore.getState()
      const target = store.users.find((u) => u.id === userId)
      if (!target) throw new Error('User not found.')
      const updated = { ...target, status, failedAttempts: status === 'active' ? 0 : target.failedAttempts }
      useAegisStore.setState({
        users: store.users.map((u) => (u.id === userId ? updated : u)),
      })
      store.appendAuditEvent(
        session.user.id,
        session.user.role,
        'user_status_updated',
        'user',
        userId,
        'warning',
        `Account status set to ${status}.`
      )
      return updated
    },
  },

  audit: {
    async listAuditEvents(session) {
      await delay()
      assertPerm(session, 'audit:read')
      return useAegisStore.getState().auditEvents
    },
  },

  compliance: {
    async listChecks(session) {
      await delay()
      assertPerm(session, 'compliance:read')
      return useAegisStore.getState().complianceChecks
    },
  },

  watermark: {
    generatePayload(input): WatermarkPayload {
      const raw = `${input.examId}|${input.centreId}|${input.paperId}|${input.sessionId}|${input.pageOrQuestionRef}`
      let hash = 0
      for (let i = 0; i < raw.length; i += 1) {
        hash = (hash * 31 + raw.charCodeAt(i)) >>> 0
      }
      const token = `WM-DEMO-${hash.toString(16).toUpperCase().padStart(8, '0')}`
      return {
        ...input,
        signatureStatus: 'unsigned_demo',
        token,
      }
    },

    verifyPayloadToken(token) {
      const validFormat = /^WM-DEMO-[0-9A-F]{8}$/.test(token.trim())
      return {
        validFormat,
        signatureStatus: 'unsigned_demo',
        decodedSummary: validFormat
          ? 'Valid demonstration watermark token format (unsigned — backend HMAC/Ed25519 verification pending integration).'
          : 'Invalid token format. Expected WM-DEMO-XXXXXXXX.',
      }
    },
  },
}
