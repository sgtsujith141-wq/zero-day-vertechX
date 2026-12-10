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

export const ORDINARY_PORTAL_ROLES: RoleId[] = [
  'exam_authority',
  'trustee',
  'centre_admin',
  'paper_setter',
  'security_ops',
  'candidate',
]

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
    label: 'Platform Maintenance',
    shortLabel: 'Maintenance',
    description: 'Independently authorized platform configuration, account governance, and security policy maintenance.',
    landingRoute: '/maintenance/admin',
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
      '/maintenance/admin',
      '/admin/users',
      '/admin/policies',
      '/audit',
      '/compliance',
      '/diagnostics',
      '/ghostoptics',
      '/ghostmark',
      '/settings',
    ],
    scopeNote: 'Maintenance interface excluded from ordinary login portal; cannot access unreleased papers or answer keys.',
  },
  exam_authority: {
    role: 'exam_authority',
    label: 'Central Authority',
    shortLabel: 'Central Authority',
    description: 'National examination lifecycle, GhostForge generation, fairness, centres, GhostLedger, and release.',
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
      '/examinations',
      '/ghostforge',
      '/fairness',
      '/centres',
      '/release',
      '/ghostledger',
      '/incidents',
      '/compliance',
      '/audit',
      '/ghostoptics',
      '/ghostmark',
      '/settings',
    ],
    scopeNote: 'Controls national lifecycle; never automatically receives unreleased content, original evidence, or trustee shares.',
  },
  paper_setter: {
    role: 'paper_setter',
    label: 'Question Setter',
    shortLabel: 'Setter',
    description: 'Confidential question authoring, editing, and quota submission within assigned topics.',
    landingRoute: '/setter',
    permissions: ['question:create_own', 'question:read_own', 'question:submit_own'],
    allowedRoutePrefixes: ['/setter', '/setter/new', '/setter/questions', '/setter/review', '/settings'],
    scopeNote: 'Isolated to own authored questions; cannot view other setters or final paper assignments.',
  },
  trustee: {
    role: 'trustee',
    label: 'Exam Trustee',
    shortLabel: 'Exam Trustee',
    description: 'Independent key custody verification and 3-of-5 release quorum authorization.',
    landingRoute: '/trustee',
    permissions: ['trustee:review', 'trustee:approve', 'release:monitor'],
    allowedRoutePrefixes: ['/trustee', '/trustee/authorize', '/trustee/status', '/trustee/history', '/release', '/settings'],
    scopeNote: 'Cannot unilaterally release papers or access other trustees’ confidential signing material.',
  },
  centre_admin: {
    role: 'centre_admin',
    label: 'Centre Superintendent',
    shortLabel: 'Centre Supt',
    description: 'Scoped centre operations: blind A/B/C selection, encrypted packages, release, candidates, and offline sync.',
    landingRoute: '/centres',
    permissions: [
      'centre:read_own',
      'centre:manage_own',
      'release:monitor',
      'release:execute',
      'incident:read_centre',
      'incident:create',
      'incident:manage',
      'audit:read',
      'ghostmark:verify',
      'ghostoptics:lab',
    ],
    allowedRoutePrefixes: [
      '/centres',
      '/centre/selection',
      '/centre/packages',
      '/release',
      '/centre/candidates',
      '/centre/offline',
      '/audit',
      '/incidents',
      '/ghostmark',
      '/ghostoptics',
      '/settings',
    ],
    scopeNote: 'Strictly scoped to assigned centre; cannot switch centres or inspect unselected papers.',
  },
  security_ops: {
    role: 'security_ops',
    label: 'Investigator',
    shortLabel: 'Investigator',
    description: 'Forensic evidence vault, GhostTrace source attribution, GhostBrain intelligence, GhostResponse, and integrity.',
    landingRoute: '/investigator',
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
      '/investigator',
      '/security-ops',
      '/investigator/evidence',
      '/ghosttrace',
      '/incidents',
      '/investigator/response',
      '/ghostledger',
      '/audit',
      '/compliance',
      '/diagnostics',
      '/centres',
      '/ghostmark',
      '/ghostoptics',
      '/settings',
    ],
    scopeNote:
      'Consolidates UI navigation only; backend enforces independent evidence, audit, and operator privileges separately.',
  },
  candidate: {
    role: 'candidate',
    label: 'Candidate',
    shortLabel: 'Candidate',
    description: 'Authenticated local examination console, instructions, response saving, and final submission.',
    landingRoute: '/candidate/instructions',
    permissions: ['exam:take'],
    allowedRoutePrefixes: [
      '/candidate/instructions',
      '/candidate/exam',
      '/candidate/submit',
      '/candidate/complete',
    ],
    scopeNote: 'Isolated distraction-free exam delivery; zero administrative, forensic, trustee, or key access.',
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
