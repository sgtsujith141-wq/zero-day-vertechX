export interface OpticsExperimentRecord {
  experimentId: string
  recordedAt: string
  mode: 'standard' | 'watermarked' | 'spatial' | 'privacy'
  displayResolution: string
  screenBrightnessPct: number
  cameraModel: string
  captureDistanceCm: number
  captureAngleDeg: number
  lightingLuxNote: string
  humanReadabilityScore: 1 | 2 | 3 | 4 | 5
  measuredOcrAccuracyPct: number | null
  watermarkRecovered: boolean
  limitations: string
  isMeasuredResult: boolean
}

export function createOpticsExperimentRecord(
  input: Omit<OpticsExperimentRecord, 'experimentId' | 'recordedAt'>
): OpticsExperimentRecord {
  return {
    ...input,
    experimentId: `EXP-${Date.now().toString(36).toUpperCase()}`,
    recordedAt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
  }
}

export function summarizeOpticsComparisons(records: OpticsExperimentRecord[]): {
  totalRuns: number
  watermarkRecoveryRate: number | null
  meanOcrAccuracyPct: number | null
} {
  if (records.length === 0) {
    return { totalRuns: 0, watermarkRecoveryRate: null, meanOcrAccuracyPct: null }
  }
  const recovered = records.filter((r) => r.watermarkRecovered).length
  const ocrRuns = records.filter((r) => r.measuredOcrAccuracyPct !== null)
  const meanOcr =
    ocrRuns.length > 0
      ? Number(
          (
            ocrRuns.reduce((acc, r) => acc + (r.measuredOcrAccuracyPct ?? 0), 0) / ocrRuns.length
          ).toFixed(1)
        )
      : null

  return {
    totalRuns: records.length,
    watermarkRecoveryRate: Number(((recovered / records.length) * 100).toFixed(1)),
    meanOcrAccuracyPct: meanOcr,
  }
}
