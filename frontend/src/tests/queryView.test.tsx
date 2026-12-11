import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { QueryView } from '@/features/live/kit'

const errQuery = (status: number, message: string) => {
  const e = Object.assign(new Error(message), { status })
  return { data: undefined, isLoading: false, error: e, refetch: () => undefined }
}

describe('QueryView', () => {
  it('shows an honest empty state (not an error) when the bound exam has not been created yet', () => {
    render(<QueryView query={errQuery(404, 'unknown exam EX-DEMO01')} title="portfolio">{() => <p>data</p>}</QueryView>)
    expect(screen.getByText('No portfolio yet')).toBeTruthy()
    expect(screen.getByText(/EX-DEMO01 has not been created by the Central Authority yet/)).toBeTruthy()
    expect(screen.queryByText(/unavailable/)).toBeNull()
    expect(screen.getByRole('button', { name: 'Check again' })).toBeTruthy()
  })

  it('re-checks a not-yet state by itself (the page fills in once the exam exists)', () => {
    vi.useFakeTimers()
    let calls = 0
    const q = { ...errQuery(404, 'unknown exam EX-DEMO01'), refetch: () => { calls += 1 } }
    render(<QueryView query={q} title="portfolio">{() => <p>data</p>}</QueryView>)
    vi.advanceTimersByTime(25_000)
    vi.useRealTimers()
    expect(calls).toBe(2)
  })

  it('treats "assignments not frozen" as a not-yet state', () => {
    render(<QueryView query={errQuery(404, 'assignments not frozen')} title="assignment commitment">{() => <p>data</p>}</QueryView>)
    expect(screen.getByText('No assignment commitment yet')).toBeTruthy()
  })

  it('treats an unregistered centre as a not-yet state', () => {
    render(<QueryView query={errQuery(404, 'HTTP 404 not_found: unknown centre C001')} title="selection options">{() => <p>data</p>}</QueryView>)
    expect(screen.getByText(/Centre C001 has not been registered/)).toBeTruthy()
  })

  it('still shows a real error for other failures', () => {
    render(<QueryView query={errQuery(500, 'boom')} title="roster">{() => <p>data</p>}</QueryView>)
    expect(screen.getByText('roster unavailable')).toBeTruthy()
  })
})

describe('evidence verification verdict', () => {
  it('reads integrity_status from the verify endpoint (was always "INTEGRITY FAILURE")', async () => {
    const { evidenceIntact } = await import('@/features/live/investigator')
    expect(evidenceIntact({ integrity_status: 'intact' })).toBe(true)
    expect(evidenceIntact({ integrity_status: 'tampered' })).toBe(false)
    expect(evidenceIntact({})).toBe(false)
  })
})
