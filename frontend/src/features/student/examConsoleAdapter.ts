import { getServices } from '@/services/factory'
import type { AuthSession, StudentExamSession, StudentQuestionView } from '@/types/generated/contracts'

/**
 * ExamConsoleAdapter isolates the student examination console from the
 * underlying delivery implementation so Phase 2/3 can swap in the authorized
 * TCS iON test console without rewriting candidate workflows.
 */
export interface ExamConsoleAdapter {
  readonly adapterName: string
  readonly isExternalConsole: boolean
  loadQuestions(session: AuthSession, sessionId: string): Promise<StudentQuestionView[]>
  persistResponse(
    session: AuthSession,
    sessionId: string,
    questionId: string,
    optionIndex: number | null,
    markForReview?: boolean
  ): Promise<StudentExamSession>
  finalizeSubmission(session: AuthSession, sessionId: string): Promise<StudentExamSession>
}

export const mockExamConsoleAdapter: ExamConsoleAdapter = {
  adapterName: 'MockExamConsoleAdapter (Standalone Dev)',
  isExternalConsole: false,
  loadQuestions(session, sessionId) {
    return getServices().exam.getExamQuestions(session, sessionId)
  },
  persistResponse(session, sessionId, questionId, optionIndex, markForReview) {
    return getServices().exam.saveAnswer(session, sessionId, questionId, optionIndex, markForReview)
  },
  finalizeSubmission(session, sessionId) {
    return getServices().exam.submitExam(session, sessionId)
  },
}

export const TCS_ION_FUTURE_ADAPTER_INFO = {
  adapterName: 'Authorized TCS iON Test Console Adapter',
  available: false,
  note: 'Disabled during standalone development; no proprietary TCS iON dependencies required.',
}
