import type { Permission, RoleId, SecurityCapability } from '@/types/generated/contracts'

/**
 * CENTRALIZED PERMISSION REGISTRY — SIX PRIMARY WORKSPACES
 *
 * SECURITY NOTICE: Client-side route guards and permission checks are strictly
 * demonstrative for the offline/mock development phase. Production authorization
 * MUST be enforced server-side on every API endpoint, with backend investigator,
 * auditor, and operator bearer tokens kept independently isolated.
 */

export const DISCONTINUED_ROUTES = ['/student', '/invigilator'] as const

export interface RoleDefinition {
  role: RoleId
  label: string
  shortLabel: string
  description: string
  landingRoute: string
  permissions: Permission[]
  allowedRoutePrefixes: string[]
  scopeNote: string
}

export const ROLE_REGISTRY: Record<RoleId, RoleDefinition> = {
  super_admin: {
    role: 'super_admin',
    label: 'Super Administrator',
    shortLabel: 'Super Admin',
    description: 'Platform governance, synthetic account administration, roles, and security policies.',
    landingRoute: '/admin/users',
    permissions: [
      'platform:configure',
      'users:read',
      'users:manage',
      'roles:inspect',
      'roles:assign',
      'policies:manage',
      'system:health',
      'system:diagnostics',
      'exam:configure',
      'audit:read',
      'compliance:read',
      'ghostoptics:lab',
      'ghostmark:verify',
    ],
    allowedRoutePrefixes: [
      '/admin/users',
      '/admin/policies',
      '/audit',
      '/compliance',
      '/diagnostics',
      '/ghostoptics',
      '/ghostmark',
      '/settings',
    ],
    scopeNote: 'Cannot access decrypted examination content or answer keys.',
  },
  exam_authority: {
    role: 'exam_authority',
    label: 'Examination Authority',
    shortLabel: 'Exam Authority',
    description: 'Central examination lifecycle, GhostForge generation, fairness analytics, centres, and release.',
    landingRoute: '/command',
    permissions: [
      'exam:configure',
      'exam:workflow',
      'paper:generate',
      'paper:read_summary',
      'fairness:read',
      'fairness:export',
      'centre:read_all',
      'release:monitor',
      'release:execute',
      'incident:read_all',
      'incident:manage',
      'audit:read',
      'compliance:read',
      'ghostoptics:lab',
      'ghostmark:verify',
    ],
    allowedRoutePrefixes: [
      '/command',
      '/ghostforge',
      '/fairness',
      '/centres',
      '/release',
      '/incidents',
      '/audit',
      '/compliance',
      '/ghostoptics',
      '/ghostmark',
      '/settings',
    ],
    scopeNote: 'Full central operational visibility across 500 centres and 1,500 candidate papers.',
  },
  paper_setter: {
    role: 'paper_setter',
    label: 'Paper Setter',
    shortLabel: 'Paper Setter',
    description: 'Author and submit synthetic questions within assigned topic and difficulty quotas.',
    landingRoute: '/setter',
    permissions: ['question:create_own', 'question:read_own', 'question:submit_own'],
    allowedRoutePrefixes: ['/setter', '/settings'],
    scopeNote: 'Isolated to own authored questions; cannot view other setters or final paper assignments.',
  },
  trustee: {
    role: 'trustee',
    label: 'Trustee',
    shortLabel: 'Trustee',
    description: 'Review release commitments and cast 3-of-5 release quorum approvals.',
    landingRoute: '/trustee',
    permissions: ['trustee:review', 'trustee:approve', 'release:monitor'],
    allowedRoutePrefixes: ['/trustee', '/release', '/settings'],
    scopeNote: 'Cannot unilaterally release papers or access other trustees’ confidential share material.',
  },
  centre_admin: {
    role: 'centre_admin',
    label: 'Centre Administrator',
    shortLabel: 'Centre Admin',
    description: 'Manage assigned centre terminals, readiness, blind selection, authorized release, and manual incidents.',
    landingRoute: '/centres',
    permissions: [
      'centre:read_own',
      'centre:manage_own',
      'release:monitor',
      'release:execute',
      'incident:read_centre',
      'incident:create',
      'incident:manage',
      'ghostmark:verify',
    ],
    allowedRoutePrefixes: ['/centres', '/release', '/incidents', '/ghostmark', '/settings'],
    scopeNote: 'Strictly scoped to assigned centre; cannot inspect unselected papers or answer keys.',
  },
  security_ops: {
    role: 'security_ops',
    label: 'Security Operations',
    shortLabel: 'Security Ops',
    description: 'Unified Security Operations console spanning investigation, security assurance, and infrastructure monitoring.',
    landingRoute: '/security-ops',
    permissions: [
      'incident:read_all',
      'incident:manage',
      'forensic:investigate',
      'forensic:export',
      'audit:read',
      'audit:export',
      'compliance:read',
      'roles:inspect',
      'system:health',
      'system:diagnostics',
      'centre:read_all',
      'ghostmark:verify',
      'ghostoptics:lab',
    ],
    allowedRoutePrefixes: [
      '/security-ops',
      '/ghosttrace',
      '/incidents',
      '/audit',
      '/compliance',
      '/diagnostics',
      '/centres',
      '/ghostmark',
      '/ghostoptics',
      '/settings',
    ],
    scopeNote:
      'Combines UI navigation only; backend enforces independent investigator, auditor, and operator capabilities separately.',
  },
}

export function hasPermission(role: RoleId | undefined, permission: Permission): boolean {
  if (!role || !(role in ROLE_REGISTRY)) return false
  return ROLE_REGISTRY[role].permissions.includes(permission)
}

export function hasSecurityCapability(
  role: RoleId | undefined,
  capabilities: SecurityCapability[] | undefined,
  required: SecurityCapability
): boolean {
  if (role !== 'security_ops') return false
  return Boolean(capabilities?.includes(required))
}

export function canAccessRoute(role: RoleId | undefined, pathname: string): boolean {
  if (!role || !(role in ROLE_REGISTRY)) return false
  if (DISCONTINUED_ROUTES.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`))) {
    return false
  }
  const def = ROLE_REGISTRY[role]
  return def.allowedRoutePrefixes.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  )
}

export function getLandingRoute(role: RoleId): string {
  return ROLE_REGISTRY[role].landingRoute
}

export const ALL_PERMISSIONS: Permission[] = Array.from(
  new Set(Object.values(ROLE_REGISTRY).flatMap((r) => r.permissions))
)
