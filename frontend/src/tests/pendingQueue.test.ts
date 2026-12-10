import { beforeEach, describe, expect, it } from 'vitest'
import { loadPending, pendingKey, savePending } from '@/features/live/pendingQueue'

// Phase 2 item 4: unsaved answers survive a reload or crash of the candidate terminal.
describe('candidate pending-answer queue', () => {
  beforeEach(() => localStorage.clear())

  it('round-trips per session and is cleared when empty', () => {
    savePending('S1', [{ question_id: 'Q0001', display_label: 'B', seq: 5 }])
    savePending('S2', [{ question_id: 'Q0002', display_label: null, seq: 6 }])
    expect(loadPending('S1')).toEqual([{ question_id: 'Q0001', display_label: 'B', seq: 5 }])
    expect(loadPending('S2')).toEqual([{ question_id: 'Q0002', display_label: null, seq: 6 }])
    savePending('S1', [])
    expect(localStorage.getItem(pendingKey('S1'))).toBeNull()
  })

  it('stores only question id, display label and seq: never question or option text', () => {
    const leaky = { question_id: 'Q0003', display_label: 'C', seq: 7, stem: 'SECRET STEM', options: ['x'] }
    savePending('S3', [leaky as never])
    const raw = localStorage.getItem(pendingKey('S3'))!
    expect(raw).not.toContain('SECRET STEM')
    expect(JSON.parse(raw)).toEqual([{ question_id: 'Q0003', display_label: 'C', seq: 7 }])
  })

  it('ignores corrupt or tampered storage', () => {
    localStorage.setItem(pendingKey('S4'), '{not json')
    expect(loadPending('S4')).toEqual([])
    localStorage.setItem(pendingKey('S4'), JSON.stringify([{ question_id: 1, display_label: 'A', seq: 1 }, { question_id: 'Q1', display_label: 'A', seq: 2 }]))
    expect(loadPending('S4')).toEqual([{ question_id: 'Q1', display_label: 'A', seq: 2 }])
  })
})
