export type SecuritySourceModule =
  | 'GhostID'
  | 'GhostShield'
  | 'GhostEye'
  | 'GhostOptics'
  | 'GhostKill'
  | 'GhostSignal'

export type SecuritySeverity = 'info' | 'low' | 'medium' | 'high' | 'critical'

export type SecurityVerificationStatus =
  | 'unverified_observation'
  | 'corroborated'
  | 'human_reviewed'
  | 'dismissed'

export interface UnifiedSecurityEvent {
  eventId: string
  sequence: number
  examId: string
  centreId: string
  hallId: string
  terminalId: string
  sessionId: string
  timestamp: string
  sourceModule: SecuritySourceModule
  detectionMethod: string
  category: string
  severity: SecuritySeverity
  observedConfidence: number | null
  verificationStatus: SecurityVerificationStatus
  evidenceRefs: string[]
  reviewRequired: boolean
  policyMode: string
  detail: string
}

export interface PipelineOptions {
  dedupWindowMs?: number
  maxEventsPerMinute?: number
  onTransmit?: (event: UnifiedSecurityEvent) => Promise<void>
  onAudit?: (event: UnifiedSecurityEvent) => void
}

export interface QueuedEventEntry {
  event: UnifiedSecurityEvent
  status: 'queued' | 'acked' | 'failed'
  attempts: number
  lastError?: string
}

/**
 * Central typed security-event pipeline connecting GhostID, GhostShield, GhostEye,
 * GhostOptics, GhostKill, and GhostSignal.
 * Performs validation, sliding-window deduplication, rate limiting, chronological
 * ordering, local queueing, retry, and acknowledgement.
 */
export class SecurityEventPipeline {
  private sequence = 0
  private readonly dedupWindowMs: number
  private readonly maxEventsPerMinute: number
  private readonly recentFingerprints = new Map<string, number>()
  private readonly rateTimestamps: number[] = []
  private readonly queue: QueuedEventEntry[] = []
  private readonly onTransmit?: (event: UnifiedSecurityEvent) => Promise<void>
  private readonly onAudit?: (event: UnifiedSecurityEvent) => void

  constructor(options: PipelineOptions = {}) {
    this.dedupWindowMs = options.dedupWindowMs ?? 5000
    this.maxEventsPerMinute = options.maxEventsPerMinute ?? 30
    this.onTransmit = options.onTransmit
    this.onAudit = options.onAudit
  }

  validate(
    draft: Omit<UnifiedSecurityEvent, 'eventId' | 'sequence' | 'timestamp'> & {
      timestamp?: string
    }
  ): { ok: true } | { ok: false; reason: string } {
    if (!draft.examId.trim() || !draft.centreId.trim() || !draft.sessionId.trim()) {
      return { ok: false, reason: 'examId, centreId, and sessionId are required.' }
    }
    if (!draft.category.trim() || !draft.detectionMethod.trim()) {
      return { ok: false, reason: 'category and detectionMethod are required.' }
    }
    if (
      draft.observedConfidence !== null &&
      (Number.isNaN(draft.observedConfidence) ||
        draft.observedConfidence < 0 ||
        draft.observedConfidence > 1)
    ) {
      return { ok: false, reason: 'observedConfidence must be null or within [0, 1].' }
    }
    return { ok: true }
  }

  async ingest(
    draft: Omit<UnifiedSecurityEvent, 'eventId' | 'sequence' | 'timestamp'> & {
      timestamp?: string
    },
    nowMs = Date.now()
  ): Promise<{ accepted: boolean; reason?: string; event?: UnifiedSecurityEvent }> {
    const valid = this.validate(draft)
    if (!valid.ok) {
      return { accepted: false, reason: valid.reason }
    }

    const fingerprint = `${draft.sessionId}:${draft.sourceModule}:${draft.category}`
    const lastSeen = this.recentFingerprints.get(fingerprint)
    if (lastSeen !== undefined && nowMs - lastSeen < this.dedupWindowMs) {
      return { accepted: false, reason: 'deduplicated_within_window' }
    }

    // Prune timestamps older than 60s
    const cutoff = nowMs - 60_000
    while (this.rateTimestamps.length > 0 && this.rateTimestamps[0]! < cutoff) {
      this.rateTimestamps.shift()
    }
    if (this.rateTimestamps.length >= this.maxEventsPerMinute) {
      return { accepted: false, reason: 'rate_limit_exceeded' }
    }

    this.recentFingerprints.set(fingerprint, nowMs)
    this.rateTimestamps.push(nowMs)
    this.sequence += 1

    const event: UnifiedSecurityEvent = {
      ...draft,
      eventId: `EVT-${String(this.sequence).padStart(5, '0')}`,
      sequence: this.sequence,
      timestamp: draft.timestamp ?? new Date(nowMs).toISOString().replace(/\.\d+Z$/, 'Z'),
    }

    const entry: QueuedEventEntry = { event, status: 'queued', attempts: 0 }
    this.queue.push(entry)
    this.onAudit?.(event)

    if (this.onTransmit) {
      await this.dispatchEntry(entry)
    }
    return { accepted: true, event }
  }

  private async dispatchEntry(entry: QueuedEventEntry): Promise<boolean> {
    if (!this.onTransmit) return false
    entry.attempts += 1
    try {
      await this.onTransmit(entry.event)
      entry.status = 'acked'
      entry.lastError = undefined
      return true
    } catch (err) {
      entry.status = 'failed'
      entry.lastError = err instanceof Error ? err.message : 'Transmission failed'
      return false
    }
  }

  async flushFailed(): Promise<{ acked: number; failed: number }> {
    let acked = 0
    let failed = 0
    for (const entry of this.queue) {
      if (entry.status !== 'acked') {
        const ok = await this.dispatchEntry(entry)
        if (ok) acked += 1
        else failed += 1
      }
    }
    return { acked, failed }
  }

  getQueueSnapshot(): QueuedEventEntry[] {
    return this.queue.slice().sort((a, b) => a.event.sequence - b.event.sequence)
  }
}
