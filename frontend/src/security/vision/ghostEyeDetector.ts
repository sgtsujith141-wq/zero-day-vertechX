export type GhostEyeObservationKind =
  | 'camera_obstructed'
  | 'multiple_subjects_in_fov'
  | 'cell_phone_in_fov'
  | 'subject_absent_from_fov'

export type GhostEyeModelStatus = 'uninitialized' | 'loading' | 'ready' | 'unavailable'

export interface DetectedObjectBox {
  bbox: [number, number, number, number]
  class: string
  score: number
}

export interface CocoSsdModelLike {
  detect: (
    img: HTMLVideoElement | HTMLCanvasElement | HTMLImageElement | ImageData,
    maxNumBoxes?: number,
    minScore?: number
  ) => Promise<DetectedObjectBox[]>
}

export interface GhostEyeObservation {
  kind: GhostEyeObservationKind
  timestamp: string
  classification: 'observation_requires_review'
  consecutiveFrames: number
  observedConfidence: number
  boundingBoxes: DetectedObjectBox[]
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
 * GhostEye local object detection engine powered by TensorFlow.js COCO-SSD.
 * Consumes real model detections (`person`, `cell phone`) with temporal
 * confirmation and cooldown deduplication; never fabricates bounding boxes
 * when the model is unavailable or offline.
 */
export class GhostEyeDetector {
  private readonly config: GhostEyeConfig
  private model: CocoSsdModelLike | null = null
  private modelStatus: GhostEyeModelStatus = 'uninitialized'
  private modelError: string | null = null
  private streaks: Record<GhostEyeObservationKind, number> = {
    camera_obstructed: 0,
    multiple_subjects_in_fov: 0,
    cell_phone_in_fov: 0,
    subject_absent_from_fov: 0,
  }
  private lastEmittedMs: Partial<Record<GhostEyeObservationKind, number>> = {}

  constructor(config: Partial<GhostEyeConfig> = {}, injectedModel?: CocoSsdModelLike) {
    this.config = { ...DEFAULT_EYE_CONFIG, ...config }
    if (injectedModel) {
      this.model = injectedModel
      this.modelStatus = 'ready'
    }
  }

  getModelInfo(): { status: GhostEyeModelStatus; error: string | null } {
    return { status: this.modelStatus, error: this.modelError }
  }

  async initializeModel(): Promise<{ ok: boolean; status: GhostEyeModelStatus; error: string | null }> {
    if (this.model && this.modelStatus === 'ready') {
      return { ok: true, status: 'ready', error: null }
    }
    this.modelStatus = 'loading'
    this.modelError = null
    try {
      const tf = await import('@tensorflow/tfjs')
      await tf.ready()
      const cocoSsd = await import('@tensorflow-models/coco-ssd')
      this.model = (await cocoSsd.load({
        base: 'lite_mobilenet_v2',
      })) as unknown as CocoSsdModelLike
      this.modelStatus = 'ready'
      return { ok: true, status: 'ready', error: null }
    } catch (err) {
      this.model = null
      this.modelStatus = 'unavailable'
      this.modelError = err instanceof Error ? err.message : 'COCO-SSD model failed to load offline'
      return { ok: false, status: 'unavailable', error: this.modelError }
    }
  }

  async inspectFrame(
    source: HTMLVideoElement | HTMLCanvasElement | ImageData | null,
    context: {
      cameraTrackLive: boolean
      centreId: string
      hallId: string
      terminalId: string
    },
    nowMs = Date.now()
  ): Promise<{
    detections: DetectedObjectBox[]
    observations: GhostEyeObservation[]
    modelStatus: GhostEyeModelStatus
  }> {
    if (!context.cameraTrackLive || !source) {
      const obs = this.evaluateObservation(
        {
          kind: 'camera_obstructed',
          detected: true,
          confidence: 1,
          boundingBoxes: [],
          centreId: context.centreId,
          hallId: context.hallId,
          terminalId: context.terminalId,
        },
        nowMs
      )
      return {
        detections: [],
        observations: obs ? [obs] : [],
        modelStatus: this.modelStatus,
      }
    }

    if (this.modelStatus !== 'ready' || !this.model) {
      return {
        detections: [],
        observations: [],
        modelStatus: this.modelStatus,
      }
    }

    const raw = await this.model.detect(source, 10, this.config.confidenceThreshold)
    const detections = raw.filter(
      (d) =>
        (d.class === 'person' || d.class === 'cell phone') &&
        d.score >= this.config.confidenceThreshold
    )

    const persons = detections.filter((d) => d.class === 'person')
    const phones = detections.filter((d) => d.class === 'cell phone')
    const observations: GhostEyeObservation[] = []

    const phoneObs = this.evaluateObservation(
      {
        kind: 'cell_phone_in_fov',
        detected: phones.length > 0,
        confidence: phones.length > 0 ? Math.max(...phones.map((p) => p.score)) : 0,
        boundingBoxes: phones,
        centreId: context.centreId,
        hallId: context.hallId,
        terminalId: context.terminalId,
      },
      nowMs
    )
    if (phoneObs) observations.push(phoneObs)

    const multiObs = this.evaluateObservation(
      {
        kind: 'multiple_subjects_in_fov',
        detected: persons.length > 1,
        confidence: persons.length > 1 ? Math.min(...persons.map((p) => p.score)) : 0,
        boundingBoxes: persons,
        centreId: context.centreId,
        hallId: context.hallId,
        terminalId: context.terminalId,
      },
      nowMs
    )
    if (multiObs) observations.push(multiObs)

    const absentObs = this.evaluateObservation(
      {
        kind: 'subject_absent_from_fov',
        detected: persons.length === 0,
        confidence: persons.length === 0 ? 1 : 0,
        boundingBoxes: [],
        centreId: context.centreId,
        hallId: context.hallId,
        terminalId: context.terminalId,
      },
      nowMs
    )
    if (absentObs) observations.push(absentObs)

    return { detections, observations, modelStatus: this.modelStatus }
  }

  evaluateObservation(
    input: {
      kind: GhostEyeObservationKind
      detected: boolean
      confidence: number
      boundingBoxes?: DetectedObjectBox[]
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
      boundingBoxes: input.boundingBoxes ?? [],
      centreId: input.centreId,
      hallId: input.hallId,
      terminalId: input.terminalId,
      fovOnlyDisclaimer:
        'Observation applies strictly within webcam field of view; requires human invigilator review.',
      noCovertDeviceScanning: true,
      noImeiOrGpsAccess: true,
    }
  }

  dispose(): void {
    this.model = null
    this.modelStatus = 'uninitialized'
    this.streaks = {
      camera_obstructed: 0,
      multiple_subjects_in_fov: 0,
      cell_phone_in_fov: 0,
      subject_absent_from_fov: 0,
    }
    this.lastEmittedMs = {}
  }
}
