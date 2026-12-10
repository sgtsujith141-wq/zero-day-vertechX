export type GhostEyeObservationKind =
  | 'camera_obstructed'
  | 'multiple_subjects_in_fov'
  | 'bright_rectangular_object_in_fov'
  | 'subject_absent_from_fov'

export interface GhostEyeObservation {
  kind: GhostEyeObservationKind
  timestamp: string
  classification: 'observation_requires_review'
  consecutiveFrames: number
  observedConfidence: number
  centreId: string
  hallId: string
  terminalId: string
  fovOnlyDisclaimer: string
  noCovertDeviceScanning: true
  noImeiOrGpsAccess: true
}

export interface GhostEyeConfig {
  requiredConsecutiveFrames: number
  cooldownMs: number
  confidenceThreshold: number
}

const DEFAULT_EYE_CONFIG: GhostEyeConfig = {
  requiredConsecutiveFrames: 3,
  cooldownMs: 10_000,
  confidenceThreshold: 0.6,
}

/**
 * GhostEye local camera observation prototype.
 * Applies temporal confirmation and cooldown deduplication so a single frame
 * never creates an incident or auto-disqualifies a candidate.
 * Covers webcam FOV only; performs zero covert scanning, IMEI lookup, or GPS tracking.
 */
export class GhostEyeDetector {
  private readonly config: GhostEyeConfig
  private streaks: Record<GhostEyeObservationKind, number> = {
    camera_obstructed: 0,
    multiple_subjects_in_fov: 0,
    bright_rectangular_object_in_fov: 0,
    subject_absent_from_fov: 0,
  }
  private lastEmittedMs: Partial<Record<GhostEyeObservationKind, number>> = {}

  constructor(config: Partial<GhostEyeConfig> = {}) {
    this.config = { ...DEFAULT_EYE_CONFIG, ...config }
  }

  evaluateObservation(
    input: {
      kind: GhostEyeObservationKind
      detected: boolean
      confidence: number
      centreId: string
      hallId: string
      terminalId: string
    },
    nowMs = Date.now()
  ): GhostEyeObservation | null {
    const meetsThreshold = input.detected && input.confidence >= this.config.confidenceThreshold
    this.streaks[input.kind] = meetsThreshold ? this.streaks[input.kind] + 1 : 0

    if (this.streaks[input.kind] < this.config.requiredConsecutiveFrames) {
      return null
    }

    const last = this.lastEmittedMs[input.kind]
    if (last !== undefined && nowMs - last < this.config.cooldownMs) {
      return null
    }

    this.lastEmittedMs[input.kind] = nowMs
    return {
      kind: input.kind,
      timestamp: new Date(nowMs).toISOString().replace(/\.\d+Z$/, 'Z'),
      classification: 'observation_requires_review',
      consecutiveFrames: this.streaks[input.kind],
      observedConfidence: Number(Math.min(1, Math.max(0, input.confidence)).toFixed(3)),
      centreId: input.centreId,
      hallId: input.hallId,
      terminalId: input.terminalId,
      fovOnlyDisclaimer:
        'Observation applies strictly within webcam field of view; requires human invigilator review.',
      noCovertDeviceScanning: true,
      noImeiOrGpsAccess: true,
    }
  }
}
