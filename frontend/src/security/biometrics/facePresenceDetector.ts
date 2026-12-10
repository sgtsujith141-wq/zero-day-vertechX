export type FaceQualityStatus = 'optimal' | 'low_light' | 'overexposed' | 'occluded' | 'no_signal'

export type FaceModelStatus = 'uninitialized' | 'loading' | 'ready' | 'unavailable'

export interface FaceBoundingBox {
  topLeft: [number, number]
  bottomRight: [number, number]
  probability: number
}

export interface FaceFrameAnalysis {
  timestamp: string
  modelStatus: FaceModelStatus
  cameraTrackLive: boolean
  meanLuminance: number
  boundingBoxes: FaceBoundingBox[]
  facePresenceDetected: boolean
  multipleFacesDetected: boolean
  noFaceDetected: boolean
  quality: FaceQualityStatus
  confidence: number
}

export interface TemporalFaceState {
  consecutivePresent: number
  consecutiveAbsent: number
  consecutiveMultiple: number
  confirmedPresent: boolean
  confirmedAbsent: boolean
  confirmedMultiple: boolean
  lastAnalysis: FaceFrameAnalysis | null
  identityMatchingSimulated: true
  livenessSimulated: true
}

export interface FaceDetectorConfig {
  confidenceThreshold: number
  requiredConsecutiveFrames: number
}

export interface BlazeFaceModelLike {
  estimateFaces: (
    input: HTMLVideoElement | HTMLCanvasElement | HTMLImageElement | ImageData,
    returnTensors?: boolean
  ) => Promise<
    Array<{
      topLeft: number[] | { arraySync?: () => number[] }
      bottomRight: number[] | { arraySync?: () => number[] }
      probability?: number | number[] | { arraySync?: () => number[] }
    }>
  >
}

const DEFAULT_CONFIG: FaceDetectorConfig = {
  confidenceThreshold: 0.7,
  requiredConsecutiveFrames: 3,
}

function toTuple(val: number[] | { arraySync?: () => number[] }): [number, number] {
  const arr = Array.isArray(val) ? val : val.arraySync ? val.arraySync() : [0, 0]
  return [Number(arr[0] ?? 0), Number(arr[1] ?? 0)]
}

function toProb(val?: number | number[] | { arraySync?: () => number[] }): number {
  if (typeof val === 'number') return val
  if (Array.isArray(val)) return Number(val[0] ?? 0)
  if (val && typeof val.arraySync === 'function') {
    const a = val.arraySync()
    return Number(a[0] ?? 0)
  }
  return 0.75
}

/**
 * Local ML face-presence detector powered by TensorFlow.js BlazeFace.
 * Uses only bounding-box model outputs + frame luminance quality checks
 * (never skin-colour heuristics, never uploads frames, and explicitly
 * separates local face presence from identity recognition/liveness).
 */
export class LocalFacePresenceDetector {
  private readonly config: FaceDetectorConfig
  private model: BlazeFaceModelLike | null = null
  private modelStatus: FaceModelStatus = 'uninitialized'
  private modelError: string | null = null
  private state: TemporalFaceState = {
    consecutivePresent: 0,
    consecutiveAbsent: 0,
    consecutiveMultiple: 0,
    confirmedPresent: false,
    confirmedAbsent: false,
    confirmedMultiple: false,
    lastAnalysis: null,
    identityMatchingSimulated: true,
    livenessSimulated: true,
  }

  constructor(config: Partial<FaceDetectorConfig> = {}, injectedModel?: BlazeFaceModelLike) {
    this.config = { ...DEFAULT_CONFIG, ...config }
    if (injectedModel) {
      this.model = injectedModel
      this.modelStatus = 'ready'
    }
  }

  getModelInfo(): { status: FaceModelStatus; error: string | null } {
    return { status: this.modelStatus, error: this.modelError }
  }

  async initializeModel(): Promise<{ ok: boolean; status: FaceModelStatus; error: string | null }> {
    if (this.model && this.modelStatus === 'ready') {
      return { ok: true, status: 'ready', error: null }
    }
    this.modelStatus = 'loading'
    this.modelError = null
    try {
      const tf = await import('@tensorflow/tfjs')
      await tf.ready()
      const blazeface = await import('@tensorflow-models/blazeface')
      this.model = (await blazeface.load({
        maxFaces: 4,
        scoreThreshold: this.config.confidenceThreshold,
      })) as unknown as BlazeFaceModelLike
      this.modelStatus = 'ready'
      return { ok: true, status: 'ready', error: null }
    } catch (err) {
      this.model = null
      this.modelStatus = 'unavailable'
      this.modelError = err instanceof Error ? err.message : 'BlazeFace model failed to load offline'
      return { ok: false, status: 'unavailable', error: this.modelError }
    }
  }

  computeLuminanceQuality(
    rgba: Uint8ClampedArray | null,
    width: number,
    height: number,
    cameraTrackLive: boolean
  ): { meanLuminance: number; quality: FaceQualityStatus } {
    if (!cameraTrackLive || !rgba || width <= 0 || height <= 0 || rgba.length < width * height * 4) {
      return { meanLuminance: 0, quality: 'no_signal' }
    }
    let lumSum = 0
    let samples = 0
    for (let y = 0; y < height; y += 2) {
      for (let x = 0; x < width; x += 2) {
        const idx = (y * width + x) * 4
        lumSum += 0.299 * rgba[idx]! + 0.587 * rgba[idx + 1]! + 0.114 * rgba[idx + 2]!
        samples += 1
      }
    }
    const meanLuminance = Number((lumSum / Math.max(1, samples)).toFixed(1))
    let quality: FaceQualityStatus = 'optimal'
    if (meanLuminance < 18) quality = 'occluded'
    else if (meanLuminance < 45) quality = 'low_light'
    else if (meanLuminance > 225) quality = 'overexposed'
    return { meanLuminance, quality }
  }

  async detectFrame(
    source: HTMLVideoElement | HTMLCanvasElement | ImageData | null,
    options: {
      cameraTrackLive: boolean
      rgba?: Uint8ClampedArray | null
      width?: number
      height?: number
    }
  ): Promise<TemporalFaceState> {
    const timestamp = new Date().toISOString().replace(/\.\d+Z$/, 'Z')
    const { meanLuminance, quality } = this.computeLuminanceQuality(
      options.rgba ?? null,
      options.width ?? 0,
      options.height ?? 0,
      options.cameraTrackLive
    )

    if (!options.cameraTrackLive || !source) {
      return this.applyTemporalDebounce({
        timestamp,
        modelStatus: this.modelStatus,
        cameraTrackLive: false,
        meanLuminance: 0,
        boundingBoxes: [],
        facePresenceDetected: false,
        multipleFacesDetected: false,
        noFaceDetected: true,
        quality: 'no_signal',
        confidence: 0,
      })
    }

    if (this.modelStatus !== 'ready' || !this.model) {
      return this.applyTemporalDebounce({
        timestamp,
        modelStatus: this.modelStatus,
        cameraTrackLive: true,
        meanLuminance,
        boundingBoxes: [],
        facePresenceDetected: false,
        multipleFacesDetected: false,
        noFaceDetected: false,
        quality,
        confidence: 0,
      })
    }

    const predictions = await this.model.estimateFaces(source, false)
    const boxes: FaceBoundingBox[] = predictions
      .map((p) => ({
        topLeft: toTuple(p.topLeft),
        bottomRight: toTuple(p.bottomRight),
        probability: Number(toProb(p.probability).toFixed(3)),
      }))
      .filter((b) => b.probability >= this.config.confidenceThreshold)

    const maxConf = boxes.length > 0 ? Math.max(...boxes.map((b) => b.probability)) : 0
    return this.applyTemporalDebounce({
      timestamp,
      modelStatus: this.modelStatus,
      cameraTrackLive: true,
      meanLuminance,
      boundingBoxes: boxes,
      facePresenceDetected: boxes.length >= 1,
      multipleFacesDetected: boxes.length > 1,
      noFaceDetected: boxes.length === 0,
      quality,
      confidence: maxConf,
    })
  }

  private applyTemporalDebounce(analysis: FaceFrameAnalysis): TemporalFaceState {
    const req = this.config.requiredConsecutiveFrames
    const consecutivePresent = analysis.facePresenceDetected ? this.state.consecutivePresent + 1 : 0
    const consecutiveAbsent = analysis.noFaceDetected ? this.state.consecutiveAbsent + 1 : 0
    const consecutiveMultiple = analysis.multipleFacesDetected ? this.state.consecutiveMultiple + 1 : 0

    this.state = {
      consecutivePresent,
      consecutiveAbsent,
      consecutiveMultiple,
      confirmedPresent: consecutivePresent >= req,
      confirmedAbsent: consecutiveAbsent >= req,
      confirmedMultiple: consecutiveMultiple >= req,
      lastAnalysis: analysis,
      identityMatchingSimulated: true,
      livenessSimulated: true,
    }
    return this.state
  }

  dispose(): void {
    this.model = null
    this.modelStatus = 'uninitialized'
    this.state = {
      consecutivePresent: 0,
      consecutiveAbsent: 0,
      consecutiveMultiple: 0,
      confirmedPresent: false,
      confirmedAbsent: false,
      confirmedMultiple: false,
      lastAnalysis: null,
      identityMatchingSimulated: true,
      livenessSimulated: true,
    }
  }
}
