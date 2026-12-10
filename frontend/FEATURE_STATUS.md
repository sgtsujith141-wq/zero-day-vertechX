# VerteX AEGIS — Frontend Six-Workspace & Integration Status

Audited against `m4/aegis-frontend` and `origin/m1/phase5-m3-integration` (`3711c36`, schema `v1.1.0` + `v1.2.0` draft `28aac11` / `forensic-1.0.0`).

## Locked Visual & UI Architecture
- **Black-and-yellow clear-glass design**: `#000000` canvas, `#FFD60A` primary yellow accent, white/grey typography, translucent `.glass-panel` containers (`border-radius: 22px`), `StatusTag` (`0px` borders), and `DotMatrixNumber` displays.
- **Locally bundled fonts**: `@fontsource/ibm-plex-sans`, `@fontsource/ibm-plex-sans-condensed`, `@fontsource/ibm-plex-mono`, `@fontsource/doto` (weights 700/800) with zero runtime Google Fonts requests.
- **Horizontal navigation shell (`AppShell`)**: Two-row top header (`VERTEX / AEGIS | EXAMINATION SECURITY PLATFORM`, UTC clock, account menu) + role-scoped Row 2 navigation tabs.

## Consolidated Six Active Workspaces
| Workspace (`RoleId`) | Landing Route | Scope & Primary Workflows |
|---|---|---|
| **Super Administrator** (`super_admin`) | `/admin/users` | Synthetic account governance, roles, security policies, audit & compliance |
| **Examination Authority** (`exam_authority`) | `/command` | Overview (countdown, 5-trustee progress, 10-stage custody strip, R01–R28 summary), GhostForge paper generation (`papers:generate` + lock), fairness analytics, 500 centres, release |
| **Paper Setter** (`paper_setter`) | `/setter` | Question authoring & submission history (strictly isolated to own questions) |
| **Trustee** (`trustee`) | `/trustee` | All 5 independent trustees casting 3-of-5 release quorum decisions |
| **Centre Administrator** (`centre_admin`) | `/centres` | Scoped centre operations, terminals, blind A/B/C selection, release & manual incident reporting |
| **Security Operations** (`security_ops`) | `/security-ops` | Unified console for GhostTrace (v1.2.0 `heuristic_score` vs `calibrated_posterior` semantics), GhostBrain D047 review decisions (`accepted`/`rejected`/`needs_more_evidence`, `executed: false`), GhostEvidence vault, Audit Trail, Compliance R01–R28, and GhostKill containment |

## Intentionally Removed from Frontend Scope
- **Student & Invigilator active workspaces**: Removed from frontend navigation, routes (`/student/exam`, `/invigilator` return Access Denied via `RouteGuard`), and `DEMO_USERS`; backend candidate APIs, `ExamConsoleAdapter`, and `AnswerOperationQueue` remain preserved as isolated external integration components.
- **Forensic Investigator, Security Auditor, Technical Operator separate UI silos**: Consolidated into **Security Operations** while enforcing capability-specific authorization independently (`securityCapabilities`, never auto-aggregating backend bearer tokens).
- **Biometrics, Camera Surveillance & ML Models**: Removed in Phase 6 cleanup (`face_sim`, `fingerprint_sim`, GhostEye, `@tensorflow/*`).
