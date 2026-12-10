# VerteX AEGIS — Frontend Six-Workspace & Security Status (Phase 7)

Audited against `m4/aegis-frontend` and `origin/m1/phase5-m3-integration` (`f411a07`, schema `v1.1.0` / `forensic-1.0.0`).

## Consolidated Six Active Workspaces
| Workspace (`RoleId`) | Landing Route | Scope & Primary Workflows |
|---|---|---|
| **Super Administrator** (`super_admin`) | `/admin/users` | Synthetic account governance, roles, security policies, audit & compliance |
| **Examination Authority** (`exam_authority`) | `/command` | Overview, GhostForge paper generation, fairness analytics, 500 centres, release, incidents |
| **Paper Setter** (`paper_setter`) | `/setter` | Question authoring & submission history (strictly isolated to own questions) |
| **Trustee** (`trustee`) | `/trustee` | All 5 independent trustees casting 3-of-5 release quorum decisions |
| **Centre Administrator** (`centre_admin`) | `/centres` | Scoped centre operations, terminals, blind A/B/C selection, release & manual incident reporting |
| **Security Operations** (`security_ops`) | `/security-ops` | Unified console organized into **Investigation**, **Security Assurance**, and **Infrastructure** + GhostKill containment & secondary GhostMark / GhostOptics tools |

## Intentionally Removed from Frontend Scope
- **Student & Invigilator active workspaces**: Removed from frontend navigation, routes (`/student/exam`, `/invigilator` return Access Denied via `RouteGuard`), and `DEMO_USERS`; backend candidate APIs, `ExamConsoleAdapter`, and `AnswerOperationQueue` remain preserved as isolated external integration components.
- **Forensic Investigator, Security Auditor, Technical Operator separate UI silos**: Consolidated into **Security Operations** presentation while enforcing capability-specific authorization independently (`securityCapabilities`, never auto-aggregating backend bearer tokens).
- **Biometrics, Camera Surveillance & ML Models**: Removed in Phase 6 cleanup (`face_sim`, `fingerprint_sim`, GhostEye, `@tensorflow/*`).
