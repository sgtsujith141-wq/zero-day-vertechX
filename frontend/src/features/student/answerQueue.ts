export interface AnswerOperation {
  opId: string
  sequence: number
  sessionId: string
  questionId: string
  optionIndex: number | null
  markForReview: boolean
  createdAt: string
  status: 'queued' | 'acked' | 'failed'
  attempts: number
  lastError?: string
}

/**
 * Reliable offline answer operation queue.
 * Ensures unique operation IDs, monotonic ordering, duplicate prevention,
 * retry after connectivity loss, and conflict safety without persisting
 * sensitive responses in ordinary browser localStorage.
 */
export class AnswerOperationQueue {
  private sequence = 0
  private operations: AnswerOperation[] = []
  private seenOpIds = new Set<string>()

  enqueue(input: {
    opId?: string
    sessionId: string
    questionId: string
    optionIndex: number | null
    markForReview?: boolean
    createdAt?: string
  }): { enqueued: boolean; operation: AnswerOperation; reason?: string } {
    const opId =
      input.opId ??
      `OP-${input.sessionId}-${input.questionId}-${this.sequence + 1}`

    if (this.seenOpIds.has(opId)) {
      const existing = this.operations.find((o) => o.opId === opId)!
      return { enqueued: false, operation: existing, reason: 'duplicate_op_id' }
    }

    // Deduplicate identical latest pending state for the same question
    const lastForQuestion = [...this.operations]
      .reverse()
      .find((o) => o.sessionId === input.sessionId && o.questionId === input.questionId)
    if (
      lastForQuestion &&
      lastForQuestion.optionIndex === input.optionIndex &&
      lastForQuestion.markForReview === Boolean(input.markForReview)
    ) {
      return { enqueued: false, operation: lastForQuestion, reason: 'duplicate_unchanged_state' }
    }

    this.sequence += 1
    const op: AnswerOperation = {
      opId,
      sequence: this.sequence,
      sessionId: input.sessionId,
      questionId: input.questionId,
      optionIndex: input.optionIndex,
      markForReview: Boolean(input.markForReview),
      createdAt: input.createdAt ?? new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
      status: 'queued',
      attempts: 0,
    }
    this.seenOpIds.add(opId)
    this.operations.push(op)
    return { enqueued: true, operation: op }
  }

  async flush(
    sender: (op: AnswerOperation) => Promise<void>
  ): Promise<{ synced: number; failed: number }> {
    const pending = this.operations
      .filter((o) => o.status !== 'acked')
      .sort((a, b) => a.sequence - b.sequence)

    let synced = 0
    let failed = 0

    for (const op of pending) {
      op.attempts += 1
      try {
        await sender(op)
        op.status = 'acked'
        op.lastError = undefined
        synced += 1
      } catch (err) {
        op.status = 'failed'
        op.lastError = err instanceof Error ? err.message : 'Sync failed'
        failed += 1
        // Preserve chronological order on failure
        break
      }
    }

    return { synced, failed }
  }

  getPendingCount(sessionId?: string): number {
    return this.operations.filter(
      (o) => o.status !== 'acked' && (!sessionId || o.sessionId === sessionId)
    ).length
  }

  getAll(): AnswerOperation[] {
    return this.operations.slice().sort((a, b) => a.sequence - b.sequence)
  }
}
