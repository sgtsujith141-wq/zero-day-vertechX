import type { Permission, RoleId } from '@/types/generated/contracts'

/**
 * CENTRALIZED PERMISSION REGISTRY
 *
 * SECURITY NOTICE: Client-side route guards and permission checks are strictly
 * demonstrative for the offline/mock development phase. Production authorization
 * MUST be enforced server-side on every API endpoint and data projection.
 */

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
    description: 'Platform configuration, synthetic user & role governance, security policies, and audit.',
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
    label: 'Key Trustee',
    shortLabel: 'Trustee',
    description: 'Review release commitments and cast 3-of-5 cryptographic release quorum approvals.',
    landingRoute: '/trustee',
    permissions: ['trustee:review', 'trustee:approve', 'release:monitor'],
    allowedRoutePrefixes: ['/trustee', '/release', '/settings'],
    scopeNote: 'Cannot unilaterally release papers or access other trustees’ confidential share material.',
  },
  centre_admin: {
    role: 'centre_admin',
    label: 'Examination Centre Administrator',
    shortLabel: 'Centre Admin',
    description: 'Manage assigned centre terminals, readiness, authorized release packages, and local incidents.',
    landingRoute: '/centres',
    permissions: [
      'centre:read_own',
      'centre:manage_own',
      'release:monitor',
      'release:execute',
      'incident:read_centre',
      'incident:create',
    ],
    allowedRoutePrefixes: ['/centres', '/release', '/incidents', '/settings'],
    scopeNote: 'Strictly scoped to assigned centre; cannot inspect unselected papers or answer keys.',
  },
  invigilator: {
    role: 'invigilator',
    label: 'Invigilator',
    shortLabel: 'Invigilator',
    description: 'Monitor assigned hall terminals, verify candidate identity, suspend and recover sessions.',
    landingRoute: '/invigilator',
    permissions: [
      'hall:monitor',
      'session:verify_identity',
      'session:suspend',
      'session:recover',
      'incident:read_centre',
      'incident:create',
      'incident:manage',
    ],
    allowedRoutePrefixes: ['/invigilator', '/identity', '/incidents', '/settings'],
    scopeNote: 'Scoped to assigned examination hall and centre.',
  },
  student: {
    role: 'student',
    label: 'Candidate (Student)',
    shortLabel: 'Student',
    description: 'Complete identity verification, system checks, examination, and submission.',
    landingRoute: '/student/exam',
    permissions: ['exam:take'],
    allowedRoutePrefixes: ['/student/exam', '/identity', '/settings'],
    scopeNote: 'Strictly isolated to own active session; no access to answer keys or admin routes.',
  },
  forensic_investigator: {
    role: 'forensic_investigator',
    label: 'Forensic Investigator',
    shortLabel: 'Forensics',
    description: 'Investigate security incidents, run GhostTrace leak attribution, and export evidence.',
    landingRoute: '/ghosttrace',
    permissions: [
      'incident:read_all',
      'incident:manage',
      'forensic:investigate',
      'forensic:export',
      'ghostmark:verify',
      'audit:read',
    ],
    allowedRoutePrefixes: ['/ghosttrace', '/incidents', '/ghostmark', '/audit', '/settings'],
    scopeNote: 'Probabilistic source attribution only; never represents inferred sources as proven guilt.',
  },
  security_auditor: {
    role: 'security_auditor',
    label: 'Security Auditor',
    shortLabel: 'Auditor',
    description: 'Read-only inspection of audit trails, compliance checks, and policy changes.',
    landingRoute: '/audit',
    permissions: ['audit:read', 'audit:export', 'compliance:read', 'roles:inspect'],
    allowedRoutePrefixes: ['/audit', '/compliance', '/settings'],
    scopeNote: 'Read-only permissions by default.',
  },
  technical_operator: {
    role: 'technical_operator',
    label: 'Technical Operator',
    shortLabel: 'Tech Ops',
    description: 'Monitor service health, terminal connectivity, integration adapters, and diagnostics.',
    landingRoute: '/diagnostics',
    permissions: ['system:health', 'system:diagnostics', 'centre:read_all'],
    allowedRoutePrefixes: ['/diagnostics', '/centres', '/settings'],
    scopeNote: 'No access to protected examination content or candidate answers.',
  },
}

export function hasPermission(role: RoleId | undefined, permission: Permission): boolean {
  if (!role) return false
  return ROLE_REGISTRY[role].permissions.includes(permission)
}

export function canAccessRoute(role: RoleId | undefined, pathname: string): boolean {
  if (!role) return false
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
