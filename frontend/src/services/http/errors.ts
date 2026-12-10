export type ApiErrorCode =
  | 'unauthorized'
  | 'forbidden'
  | 'not_found'
  | 'conflict'
  | 'validation_error'
  | 'not_implemented'
  | 'service_unavailable'
  | 'timeout'
  | 'network_unreachable'
  | 'http_error'

export class ApiHttpError extends Error {
  readonly status: number
  readonly code: ApiErrorCode
  readonly detail: string
  readonly path: string
  readonly isTimeout: boolean
  /** Machine-readable backend error code, e.g. before_release_time, no_quorum, role_mismatch. */
  readonly backendCode?: string

  constructor(params: {
    status: number
    code: ApiErrorCode
    detail: string
    path: string
    isTimeout?: boolean
    backendCode?: string
  }) {
    super(`HTTP ${params.status} (${params.backendCode ?? params.code}) at ${params.path}: ${params.detail}`)
    this.name = 'ApiHttpError'
    this.status = params.status
    this.code = params.code
    this.detail = params.detail
    this.path = params.path
    this.isTimeout = Boolean(params.isTimeout)
    this.backendCode = params.backendCode
  }
}

export function classifyHttpStatus(status: number): ApiErrorCode {
  switch (status) {
    case 401:
      return 'unauthorized'
    case 403:
      return 'forbidden'
    case 404:
      return 'not_found'
    case 409:
      return 'conflict'
    case 422:
      return 'validation_error'
    case 501:
      return 'not_implemented'
    case 503:
      return 'service_unavailable'
    default:
      return 'http_error'
  }
}
