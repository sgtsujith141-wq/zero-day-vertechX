/** Candidate pending-answer queue persistence (Phase 2 item 4). */

export interface PendingAnswer {
  question_id: string
  display_label: string | null
  seq: number
}
/** Per-session pending-answer queue in localStorage. Only ids, labels and seq: no question content. */
export const pendingKey = (sid: string) => `gp:pending:${sid}`
export function loadPending(sid: string): PendingAnswer[] {
  try {
    const raw = JSON.parse(localStorage.getItem(pendingKey(sid)) ?? '[]') as unknown
    if (!Array.isArray(raw)) return []
    return raw.filter(
      (x): x is PendingAnswer =>
        !!x && typeof x.question_id === 'string' && (typeof x.display_label === 'string' || x.display_label === null) && typeof x.seq === 'number'
    )
  } catch {
    return []
  }
}
export function savePending(sid: string, q: PendingAnswer[]) {
  try {
    if (q.length) localStorage.setItem(pendingKey(sid), JSON.stringify(q.map(({ question_id, display_label, seq }) => ({ question_id, display_label, seq }))))
    else localStorage.removeItem(pendingKey(sid))
  } catch {
    /* storage full or disabled: the in-memory queue still retries */
  }
}
