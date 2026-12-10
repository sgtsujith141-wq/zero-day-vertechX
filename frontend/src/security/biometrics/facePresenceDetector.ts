export type FaceQualityStatus = 'optimal' | 'low_light' | 'overexposed' | 'occluded' | 'no_signal'

export interface FaceFrameAnalysis {
  timestamp: string
  cameraTrackLive: boolean
  meanLuminance: number
  centerSkinRatio: number
  subjectRegionsDetected: number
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
  minSkinRatio: number
}

const DEFAULT_CONFIG: FaceDetectorConfig = {
  confidenceThreshold: 0.55,
  requiredConsecutiveFrames: 3,
  minSkinRatio: 0.14,
}

/**
 * Local browser face-presence and image-quality analyzer.
 * Operates strictly on transient pixel buffers in memory — never uploads or persists frames.
 * Explicitly distinguishes local face-presence detection from face recognition/identity matching.
 */
export class LocalFacePresenceDetector {
  private readonly config: FaceDetectorConfig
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

  constructor(config: Partial<FaceDetectorConfig> = {}) {
    this.config = { ...DEFAULT_CONFIG, ...config }
  }

  analyzePixels(
    rgba: Uint8ClampedArray,
    width: number,
    height: number,
    cameraTrackLive = true
  ): TemporalFaceState {
    if (!cameraTrackLive || width <= 0 || height <= 0 || rgba.length < width * height * 4) {
      const dead: FaceFrameAnalysis = {
        timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
        cameraTrackLive: false,
        meanLuminance: 0,
        centerSkinRatio: 0,
        subjectRegionsDetected: 0,
        facePresenceDetected: false,
        multipleFacesDetected: false,
        noFaceDetected: true,
        quality: 'no_signal',
        confidence: 0,
      }
      return this.applyTemporalDebounce(dead)
    }

    let lumSum = 0
    let centerPixels = 0
    let centerSkin = 0
    let leftSkin = 0
    let rightSkin = 0
    let sidePixels = 0

    const x0 = Math.floor(width * 0.28)
    const x1 = Math.floor(width * 0.72)
    const y0 = Math.floor(height * 0.15)
    const y1 = Math.floor(height * 0.85)

    for (let y = 0; y < height; y += 2) {
      for (let x = 0; x < width; x += 2) {
        const idx = (y * width + x) * 4
        const r = rgba[idx]!
        const g = rgba[idx + 1]!
        const b = rgba[idx + 2]!
        const lum = 0.299 * r + 0.587 * g + 0.114 * b
        lumSum += lum

        // Generalized YCbCr skin-chrominance heuristic for local presence bounding
        const cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
        const cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
        const isSkin = cb >= 77 && cb <= 127 && cr >= 133 && cr <= 173 && lum > 35

        if (x >= x0 && x <= x1 && y >= y0 && y <= y1) {
          centerPixels += 1
          if (isSkin) centerSkin += 1
        } else {
          sidePixels += 1
          if (isSkin) {
            if (x < x0) leftSkin += 1
            else rightSkin += 1
          }
        }
      }
    }

    const totalSamples = Math.max(1, Math.ceil(width / 2) * Math.ceil(height / 2))
    const meanLuminance = lumSum / totalSamples
    const centerSkinRatio = centerSkin / Math.max(1, centerPixels)
    const leftRatio = leftSkin / Math.max(1, sidePixels / 2)
    const rightRatio = rightSkin / Math.max(1, sidePixels / 2)

    let quality: FaceQualityStatus = 'optimal'
    if (meanLuminance < 18) quality = 'occluded'
    else if (meanLuminance < 45) quality = 'low_light'
    else if (meanLuminance > 225) quality = 'overexposed'

    const presentScore = Math.min(1, centerSkinRatio / Math.max(0.01, this.config.minSkinRatio * 2))
    const confidence =
      quality === 'occluded' ? 0 : Number(Math.min(0.99, presentScore).toFixed(3))

    const facePresenceDetected =
      quality !== 'occluded' &&
      centerSkinRatio >= this.config.minSkinRatio &&
      confidence >= this.config.confidenceThreshold

    const multipleFacesDetected =
      facePresenceDetected &&
      (leftRatio >= this.config.minSkinRatio * 1.1 || rightRatio >= this.config.minSkinRatio * 1.1)

    const subjectRegionsDetected =
      (facePresenceDetected ? 1 : 0) +
      (leftRatio >= this.config.minSkinRatio * 1.1 ? 1 : 0) +
      (rightRatio >= this.config.minSkinRatio * 1.1 ? 1 : 0)

    return this.applyTemporalDebounce({
      timestamp: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
      cameraTrackLive,
      meanLuminance: Number(meanLuminance.toFixed(1)),
      centerSkinRatio: Number(centerSkinRatio.toFixed(3)),
      subjectRegionsDetected,
      facePresenceDetected,
      multipleFacesDetected,
      noFaceDetected: !facePresenceDetected,
      quality,
      confidence,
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

  reset(): void {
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
