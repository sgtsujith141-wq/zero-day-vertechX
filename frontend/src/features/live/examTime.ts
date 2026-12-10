/**
 * Exam-creation form helpers (D053).
 *
 * A `<input type="datetime-local">` value ("YYYY-MM-DDTHH:mm") has no zone and the browser reads it as LOCAL
 * time. The old default was `new Date(...).toISOString().slice(0, 16)`: a UTC wall-clock string, which an IST
 * (UTC+5:30) browser then read as local, sending a T about 5 h in the past. Every conversion goes through here.
 */

export const EXAM_ID_RE = /^EX-[A-Z0-9]{2,12}$/
/** Client-side minimum lead time; the time service is still the authority on "now". */
export const MIN_LEAD_MINUTES = 5

const pad = (n: number) => String(n).padStart(2, '0')

/** Local wall-clock value for a datetime-local input. */
export function toLocalInputValue(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function defaultReleaseInput(nowMs: number = Date.now(), leadMinutes = 30): string {
  return toLocalInputValue(new Date(nowMs + leadMinutes * 60_000))
}

/** datetime-local value (local time) -> canonical UTC "YYYY-MM-DDTHH:MM:SSZ", or null if unparseable. */
export function releaseIsoFromInput(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/.test(value)) return null
  const d = new Date(value) // no offset in the string -> parsed as local time (ECMAScript date-time form)
  if (Number.isNaN(d.getTime())) return null
  return d.toISOString().replace(/\.\d+Z$/, 'Z')
}

export interface ExamDraftCheck {
  examId: string
  idError: string | null
  timeError: string | null
  iso: string | null
  /** Human-readable T in the browser's zone and in UTC, shown before submitting. */
  localLabel: string | null
  utcLabel: string | null
  minutesAhead: number | null
  ok: boolean
}

export function checkExamDraft(rawId: string, releaseInput: string, nowMs: number = Date.now(),
  minLead = MIN_LEAD_MINUTES): ExamDraftCheck {
  const examId = rawId.trim().toUpperCase()
  let idError: string | null = null
  if (!examId) idError = 'Enter an examination ID, e.g. EX-DEMO01.'
  else if (!EXAM_ID_RE.test(examId))
    idError = `"${examId}" is not valid: use EX- followed by 2–12 capital letters or digits, no further hyphens (e.g. EX-VERTECHX14).`

  const iso = releaseIsoFromInput(releaseInput)
  let timeError: string | null = null
  let minutesAhead: number | null = null
  let localLabel: string | null = null
  let utcLabel: string | null = null
  if (!iso) timeError = 'Enter a release date and time.'
  else {
    const t = new Date(iso)
    minutesAhead = Math.floor((t.getTime() - nowMs) / 60_000)
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone
    localLabel = `${t.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })} (${zone})`
    utcLabel = `${iso.replace('T', ' ').replace(/:00Z$/, '')} UTC`
    if (t.getTime() <= nowMs) timeError = `T is ${Math.ceil((nowMs - t.getTime()) / 60_000)} min in the past. Choose a future time.`
    else if (minutesAhead < minLead)
      timeError = `T is only ${minutesAhead} min away; choose at least ${minLead} min ahead so the pipeline can be prepared.`
  }
  return { examId, idError, timeError, iso, localLabel, utcLabel, minutesAhead, ok: !idError && !timeError }
}
