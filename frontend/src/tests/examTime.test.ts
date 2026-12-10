import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { checkExamDraft, defaultReleaseInput, releaseIsoFromInput } from '@/features/live/examTime'
import { formatBackendDetail } from '@/services/live/liveApi'

// Reproduces the "Create examination rejected (422)" bug from an IST (UTC+5:30) Mac (D053).
// Node re-reads process.env.TZ on change; the app tsconfig has no node types, so reach it via globalThis.
const env = (globalThis as unknown as { process: { env: Record<string, string | undefined> } }).process.env

describe('exam release time under a non-UTC zone', () => {
  const prevTz = env.TZ
  beforeAll(() => {
    env.TZ = 'Asia/Kolkata'
  })
  afterAll(() => {
    env.TZ = prevTz
  })

  const now = Date.UTC(2026, 11, 11, 4, 0, 0) // 04:00Z = 09:30 IST

  it('runs in IST', () => {
    expect(new Date(now).getTimezoneOffset()).toBe(-330)
  })

  it('the old default (UTC string in a local field) was ~5 h in the past', () => {
    const old = new Date(now + 30 * 60_000).toISOString().slice(0, 16)
    const sent = new Date(releaseIsoFromInput(old)!).getTime()
    expect(Math.round((sent - now) / 60_000)).toBe(-300)
    expect(checkExamDraft('EX-DEMO01', old, now).timeError).toMatch(/in the past/)
  })

  it('the new default is 30 min ahead in local time and sent as the matching UTC instant', () => {
    const input = defaultReleaseInput(now)
    expect(input).toBe('2026-12-11T10:00')
    expect(releaseIsoFromInput(input)).toBe('2026-12-11T04:30:00Z')
    const c = checkExamDraft('ex-demo01', input, now)
    expect(c.ok).toBe(true)
    expect(c.examId).toBe('EX-DEMO01')
    expect(c.minutesAhead).toBe(30)
    expect(c.utcLabel).toBe('2026-12-11 04:30 UTC')
    expect(c.localLabel).toBeTruthy()
  })

  it('enforces the minimum lead time client-side', () => {
    const c = checkExamDraft('EX-DEMO01', defaultReleaseInput(now, 2), now)
    expect(c.ok).toBe(false)
    expect(c.timeError).toMatch(/only 2 min away/)
  })
})

describe('exam ID validation', () => {
  it.each(['EX-VERTECHX-14', 'EX-A', 'EXDEMO01', 'EX-ABCDEFGHIJKLM', ''])('rejects %j', (id) => {
    expect(checkExamDraft(id, '2099-01-01T10:00').idError).not.toBeNull()
  })
  it.each(['EX-DEMO01', 'EX-VERTECHX14', 'ex-live01'])('accepts %j', (id) => {
    expect(checkExamDraft(id, '2099-01-01T10:00').idError).toBeNull()
  })
})

describe('backend detail formatting', () => {
  it('renders FastAPI validation arrays as field: message', () => {
    expect(formatBackendDetail([{ loc: ['body', 'exam_id'], msg: "String should match pattern '^EX-[A-Z0-9]{2,12}$'" }]))
      .toBe("exam_id: String should match pattern '^EX-[A-Z0-9]{2,12}$'")
    expect(formatBackendDetail('plain')).toBe('plain')
  })
})
