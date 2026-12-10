/**
 * Live backend client for the six workspaces.
 *
 * - centralFetch: central authority API. The in-memory session bearer (session.sessionId in live mode) is
 *   attached automatically; 401 marks the session expired so the shell returns to the login portal.
 * - localFetch: the centre's own examination server (/local/v1), authenticated by HttpOnly centre-session cookies
 *   (superintendent and candidate); a session id alone never authorizes anything.
 * - Never falls back to mock data. Every failure surfaces as ApiHttpError with the backend's code/detail.
 */
import { getRuntimeConfig } from '@/services/config'
import { ApiHttpError, classifyHttpStatus } from '@/services/http/errors'
import { useAegisStore } from '@/stores/aegisStore'

export interface FetchOptions {
  method?: 'GET' | 'POST' | 'PUT'
  body?: unknown
  /** Exact bytes to send (e.g. evidence); takes precedence over body and is never re-serialised. */
  rawBody?: Uint8Array
  headers?: Record<string, string>
  auth?: boolean
  timeoutMs?: number
}

async function doFetch<T>(base: string, path: string, opts: FetchOptions, onUnauthorized?: () => void): Promise<T> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), opts.timeoutMs ?? 20_000)
  let res: Response
  try {
    res = await fetch(`${base}${path}`, {
      method: opts.method ?? 'GET',
      headers: {
        ...(opts.rawBody !== undefined
          ? { 'Content-Type': 'application/octet-stream' }
          : opts.body !== undefined
            ? { 'Content-Type': 'application/json' }
            : {}),
        ...(opts.headers ?? {}),
      },
      body: opts.rawBody !== undefined ? (opts.rawBody as BodyInit) : opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: controller.signal,
      cache: 'no-store',
    })
  } catch (err) {
    const aborted = err instanceof DOMException && err.name === 'AbortError'
    throw new ApiHttpError({
      status: aborted ? 408 : 0,
      code: aborted ? 'timeout' : 'network_unreachable',
      detail: aborted
        ? 'Request timed out; verify the server state before retrying.'
        : `Cannot reach ${base || 'this server'} (network disconnected or service stopped).`,
      path,
      isTimeout: aborted,
    })
  } finally {
    window.clearTimeout(timer)
  }
  if (!res.ok) {
    let detail = res.statusText
    let backendCode: string | undefined
    try {
      const body = (await res.json()) as { detail?: unknown; code?: string }
      backendCode = body.code
      detail = formatBackendDetail(body.detail ?? body)
    } catch {
      /* non-JSON error body */
    }
    if (res.status === 401 && onUnauthorized) onUnauthorized()
    throw new ApiHttpError({ status: res.status, code: classifyHttpStatus(res.status), detail, path, backendCode })
  }
  return (await res.json()) as T
}

/** D055: a superintendent signed in on the centre server holds an HttpOnly centre cookie, not a central bearer. */
export const CENTRE_LOCAL_SESSION_PREFIX = 'centre-local:'
export function isCentreLocalSession(): boolean {
  return useAegisStore.getState().session?.sessionId.startsWith(CENTRE_LOCAL_SESSION_PREFIX) ?? false
}

export function centralFetch<T>(path: string, opts: FetchOptions = {}): Promise<T> {
  const { apiBaseUrl } = getRuntimeConfig()
  const session = useAegisStore.getState().session
  const headers = { ...(opts.headers ?? {}) }
  const centreLocal = isCentreLocalSession()
  if (opts.auth !== false && session && !session.isSimulated && session.user.role !== 'candidate' && !centreLocal) {
    headers.Authorization = `Bearer ${session.sessionId}`
  }
  // A centre-local session has no central bearer: a 401 from central is that panel's error, not a logout.
  return doFetch<T>(apiBaseUrl, path, { ...opts, headers }, opts.auth !== false && !centreLocal
    ? () => useAegisStore.getState().markSessionExpired()
    : undefined)
}

export function localApiConfigured(): boolean {
  return getRuntimeConfig().localApiBaseUrl !== null
}

export function localFetch<T>(path: string, opts: FetchOptions & { operator?: boolean } = {}): Promise<T> {
  const { localApiBaseUrl } = getRuntimeConfig()
  if (localApiBaseUrl === null) {
    return Promise.reject(
      new ApiHttpError({
        status: 0,
        code: 'service_unavailable',
        detail: 'No centre examination server on this host. Open this workspace on the centre laptop.',
        path,
      })
    )
  }
  // Centre sessions (superintendent and candidate) are HttpOnly same-origin cookies; X-GP-Request is the
  // CSRF guard the centre server requires on every state-changing cookie-authenticated request (D051).
  const headers: Record<string, string> = { 'X-GP-Request': '1', ...(opts.headers ?? {}) }
  return doFetch<T>(localApiBaseUrl, path, { ...opts, headers })
}

/** FastAPI validation errors arrive as [{loc, msg}]; render them as "field: message" instead of raw JSON. */
export function formatBackendDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.every((e) => e && typeof e === 'object' && 'msg' in e)) {
    return detail
      .map((e: { loc?: unknown[]; msg: string }) => {
        const field = Array.isArray(e.loc) ? e.loc.filter((x) => x !== 'body').join('.') : ''
        return field ? `${field}: ${e.msg}` : e.msg
      })
      .join('; ')
  }
  return JSON.stringify(detail)
}

export function describeError(err: unknown): string {
  if (err instanceof ApiHttpError) {
    return `${err.status ? `HTTP ${err.status}` : 'Unreachable'}${err.backendCode ? ` ${err.backendCode}` : ''}: ${err.detail}`
  }
  return err instanceof Error ? err.message : String(err)
}
