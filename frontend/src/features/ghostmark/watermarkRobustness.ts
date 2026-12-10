export type PerturbationType =
  | 'crop_50pct'
  | 'resize_50pct'
  | 'jpeg_compression'
  | 'screenshot_capture'
  | 'mobile_photo'
  | 'brightness_shift'

export interface WatermarkRobustnessTrial {
  trialId: string
  examId: string
  centreId: string
  paperId: string
  sessionId: string
  questionRef: string
  perturbation: PerturbationType
  tokenRecovered: boolean
  signatureStatus: 'unsigned_demo' | 'backend_signed'
  notes: string
}

/**
 * Simulates deterministic distributed tile survival check across perturbations.
 * Never claims an unsigned demo identifier is cryptographically verified or
 * proves individual guilt.
 */
export function evaluateTiledWatermarkSurvival(input: {
  tileCount: number
  retainedFraction: number
  perturbation: PerturbationType
}): { intactTiles: number; recoverable: boolean; disclaimer: string } {
  const retained = Math.max(0, Math.min(1, input.retainedFraction))
  const intactTiles = Math.floor(input.tileCount * retained)
  return {
    intactTiles,
    recoverable: intactTiles >= 1,
    disclaimer:
      'Recovered watermark tiles indicate session exposure context only and do not establish individual guilt.',
  }
}
