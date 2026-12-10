import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/app/layouts/AppShell'
import { ExamLayout } from '@/app/layouts/ExamLayout'
import { UserManagementPage } from '@/features/administration/UserManagementPage'
import { AuditTrailPage } from '@/features/audit/AuditTrailPage'
import { LoginPortalPage } from '@/features/auth/LoginPortalPage'
import { CandidateExamPage } from '@/features/candidate/CandidateExamPage'
import { CentreCandidatesPage } from '@/features/centre/CentreCandidatesPage'
import { CentreOfflinePage } from '@/features/centre/CentreOfflinePage'
import { CentrePackagesPage } from '@/features/centre/CentrePackagesPage'
import { CentreSelectionPage } from '@/features/centre/CentreSelectionPage'
import { CentreMonitoringPage } from '@/features/centres/CentreMonitoringPage'
import { CompliancePage } from '@/features/compliance/CompliancePage'
import { CommandCentrePage } from '@/features/dashboard/CommandCentrePage'
import { DiagnosticsPage } from '@/features/diagnostics/DiagnosticsPage'
import { ExaminationsPage } from '@/features/examinations/ExaminationsPage'
import { FairnessAnalyticsPage } from '@/features/fairness/FairnessAnalyticsPage'
import { GhostForgePage } from '@/features/ghostforge/GhostForgePage'
import { PaperSetterPage } from '@/features/ghostforge/PaperSetterPage'
import { GhostLedgerPage } from '@/features/ghostledger/GhostLedgerPage'
import { GhostMarkPage } from '@/features/ghostmark/GhostMarkPage'
import { GhostOpticsLabPage } from '@/features/ghostoptics/GhostOpticsLabPage'
import { GhostTracePage } from '@/features/ghosttrace/GhostTracePage'
import { GhostIdWorkspace } from '@/features/identity/GhostIdWorkspace'
import { IncidentsPage } from '@/features/incidents/IncidentsPage'
import { EvidenceVaultPage } from '@/features/investigator/EvidenceVaultPage'
import { GhostResponsePage } from '@/features/investigator/GhostResponsePage'
import { SecureReleasePage } from '@/features/release/SecureReleasePage'
import { SecurityOperationsPage } from '@/features/security/SecurityOperationsPage'
import { SettingsPage } from '@/features/settings/SettingsPage'
import { TrusteeQuorumPage } from '@/features/trustees/TrusteeQuorumPage'
import { RouteGuard } from '@/security/guards/RouteGuard'
import { getLandingRoute } from '@/security/permissions/registry'
import { useAegisStore } from '@/stores/aegisStore'
import { getRuntimeConfig } from '@/services/config'
import { LiveCentres, LiveCompliance, LiveLedger, LiveAudit } from '@/features/live/assurance'
import { LiveCandidateExam } from '@/features/live/candidate'
import {
  LiveCentreCandidates,
  LiveCentreHome,
  LiveCentreOffline,
  LiveCentrePackages,
  LiveCentreSelection,
} from '@/features/live/centre'
import { LiveCommandCentre, LiveExaminations, LiveFairness, LiveGhostForge } from '@/features/live/central'
import {
  LiveEvidenceVault,
  LiveGhostResponse,
  LiveGhostTrace,
  LiveIncidents,
  LiveInvestigatorHome,
} from '@/features/live/investigator'
import { LiveSecureRelease, LiveTrustee } from '@/features/live/release'
import { LiveSetter } from '@/features/live/setter'
import { LiveUnavailable } from '@/features/live/unavailable'

/** Live deployments render the real-API view; the mock view exists only in development/demo builds. */
function pick(live: React.ReactNode, mock: React.ReactNode): React.ReactNode {
  return getRuntimeConfig().dataMode === 'live' ? live : mock
}

function CentresRoute() {
  const role = useAegisStore((s) => s.session?.user.role)
  return role === 'centre_admin' ? <LiveCentreHome /> : <LiveCentres />
}

function ProtectedWorkspace({ children }: { children: React.ReactNode }) {
  return (
    <RouteGuard>
      <AppShell>{children}</AppShell>
    </RouteGuard>
  )
}

function ProtectedCandidateWorkspace({ children }: { children: React.ReactNode }) {
  return (
    <RouteGuard>
      <ExamLayout>{children}</ExamLayout>
    </RouteGuard>
  )
}

export function AppRouter() {
  const session = useAegisStore((s) => s.session)

  return (
    <Routes>
      <Route
        path="/"
        element={
          session ? (
            <Navigate to={getLandingRoute(session.user.role)} replace />
          ) : (
            <Navigate to="/login" replace />
          )
        }
      />
      <Route path="/login" element={<LoginPortalPage />} />
      <Route path="/maintenance/login" element={<LoginPortalPage maintenanceOnly />} />

      {/* Central Authority */}
      <Route path="/command" element={<ProtectedWorkspace>{pick(<LiveCommandCentre />, <CommandCentrePage />)}</ProtectedWorkspace>} />
      <Route path="/examinations" element={<ProtectedWorkspace>{pick(<LiveExaminations />, <ExaminationsPage />)}</ProtectedWorkspace>} />
      <Route path="/ghostforge" element={<ProtectedWorkspace>{pick(<LiveGhostForge />, <GhostForgePage />)}</ProtectedWorkspace>} />
      <Route path="/fairness" element={<ProtectedWorkspace>{pick(<LiveFairness />, <FairnessAnalyticsPage />)}</ProtectedWorkspace>} />
      <Route path="/ghostledger" element={<ProtectedWorkspace>{pick(<LiveLedger />, <GhostLedgerPage />)}</ProtectedWorkspace>} />

      {/* Question Setter */}
      <Route path="/setter" element={<ProtectedWorkspace>{pick(<LiveSetter section="overview" />, <PaperSetterPage section="overview" />)}</ProtectedWorkspace>} />
      <Route path="/setter/new" element={<ProtectedWorkspace>{pick(<LiveSetter section="new" />, <PaperSetterPage section="new" />)}</ProtectedWorkspace>} />
      <Route path="/setter/questions" element={<ProtectedWorkspace>{pick(<LiveSetter section="questions" />, <PaperSetterPage section="questions" />)}</ProtectedWorkspace>} />
      <Route path="/setter/review" element={<ProtectedWorkspace>{pick(<LiveSetter section="review" />, <PaperSetterPage section="review" />)}</ProtectedWorkspace>} />

      {/* Exam Trustee */}
      <Route path="/trustee" element={<ProtectedWorkspace>{pick(<LiveTrustee section="overview" />, <TrusteeQuorumPage section="overview" />)}</ProtectedWorkspace>} />
      <Route path="/trustee/authorize" element={<ProtectedWorkspace>{pick(<LiveTrustee section="authorize" />, <TrusteeQuorumPage section="authorize" />)}</ProtectedWorkspace>} />
      <Route path="/trustee/status" element={<ProtectedWorkspace>{pick(<LiveTrustee section="status" />, <TrusteeQuorumPage section="status" />)}</ProtectedWorkspace>} />
      <Route path="/trustee/history" element={<ProtectedWorkspace>{pick(<LiveTrustee section="history" />, <TrusteeQuorumPage section="history" />)}</ProtectedWorkspace>} />

      {/* Centre Superintendent & Release */}
      <Route path="/centres" element={<ProtectedWorkspace>{pick(<CentresRoute />, <CentreMonitoringPage />)}</ProtectedWorkspace>} />
      <Route path="/centre/selection" element={<ProtectedWorkspace>{pick(<LiveCentreSelection />, <CentreSelectionPage />)}</ProtectedWorkspace>} />
      <Route path="/centre/packages" element={<ProtectedWorkspace>{pick(<LiveCentrePackages />, <CentrePackagesPage />)}</ProtectedWorkspace>} />
      <Route path="/centre/candidates" element={<ProtectedWorkspace>{pick(<LiveCentreCandidates />, <CentreCandidatesPage />)}</ProtectedWorkspace>} />
      <Route path="/centre/offline" element={<ProtectedWorkspace>{pick(<LiveCentreOffline />, <CentreOfflinePage />)}</ProtectedWorkspace>} />
      <Route path="/release" element={<ProtectedWorkspace>{pick(<LiveSecureRelease />, <SecureReleasePage />)}</ProtectedWorkspace>} />

      {/* Investigator (consolidated forensics, assurance & diagnostics) */}
      <Route path="/investigator" element={<ProtectedWorkspace>{pick(<LiveInvestigatorHome />, <SecurityOperationsPage />)}</ProtectedWorkspace>} />
      <Route path="/security-ops" element={<ProtectedWorkspace>{pick(<LiveInvestigatorHome />, <SecurityOperationsPage />)}</ProtectedWorkspace>} />
      <Route path="/investigator/evidence" element={<ProtectedWorkspace>{pick(<LiveEvidenceVault />, <EvidenceVaultPage />)}</ProtectedWorkspace>} />
      <Route path="/investigator/response" element={<ProtectedWorkspace>{pick(<LiveGhostResponse />, <GhostResponsePage />)}</ProtectedWorkspace>} />
      <Route path="/ghosttrace" element={<ProtectedWorkspace>{pick(<LiveGhostTrace />, <GhostTracePage />)}</ProtectedWorkspace>} />
      <Route path="/incidents" element={<ProtectedWorkspace>{pick(<LiveIncidents />, <IncidentsPage />)}</ProtectedWorkspace>} />

      {/* Restored Isolated Candidate Examination Portal */}
      <Route path="/candidate/instructions" element={<ProtectedCandidateWorkspace>{pick(<LiveCandidateExam stage="instructions" />, <CandidateExamPage stage="instructions" />)}</ProtectedCandidateWorkspace>} />
      <Route path="/candidate/exam" element={<ProtectedCandidateWorkspace>{pick(<LiveCandidateExam stage="exam" />, <CandidateExamPage stage="exam" />)}</ProtectedCandidateWorkspace>} />
      <Route path="/candidate/submit" element={<ProtectedCandidateWorkspace>{pick(<LiveCandidateExam stage="submit" />, <CandidateExamPage stage="submit" />)}</ProtectedCandidateWorkspace>} />
      <Route path="/candidate/complete" element={<ProtectedCandidateWorkspace>{pick(<LiveCandidateExam stage="complete" />, <CandidateExamPage stage="complete" />)}</ProtectedCandidateWorkspace>} />

      {/* Assurance, Shared & Maintenance */}
      <Route path="/identity" element={<ProtectedWorkspace>{pick(<LiveUnavailable title="GhostID" reason="Biometric / device identity verification has no backend implementation. Candidates authenticate with candidate ID and admit-card PIN on the centre server." />, <GhostIdWorkspace />)}</ProtectedWorkspace>} />
      <Route path="/ghostoptics" element={<ProtectedWorkspace>{pick(<LiveUnavailable title="GhostOptics" reason="Anti-photography screen rendering is a deferred research feature with no backend enforcement." />, <GhostOpticsLabPage />)}</ProtectedWorkspace>} />
      <Route path="/ghostmark" element={<ProtectedWorkspace>{pick(<LiveUnavailable title="GhostMark" reason="Per-candidate watermarking is not implemented in the backend. Leak attribution uses paper composition (GhostTrace)." />, <GhostMarkPage />)}</ProtectedWorkspace>} />
      <Route path="/audit" element={<ProtectedWorkspace>{pick(<LiveAudit />, <AuditTrailPage />)}</ProtectedWorkspace>} />
      <Route path="/compliance" element={<ProtectedWorkspace>{pick(<LiveCompliance />, <CompliancePage />)}</ProtectedWorkspace>} />
      <Route path="/diagnostics" element={<ProtectedWorkspace>{pick(<LiveUnavailable title="Diagnostics" reason="Use the health checks in docs/DEPLOYMENT.md (central /health, centre /local/v1/status, time service /health)." />, <DiagnosticsPage />)}</ProtectedWorkspace>} />
      <Route path="/maintenance/admin" element={<ProtectedWorkspace>{pick(<LiveUnavailable title="User Management" reason="Accounts are provisioned on the main host with python -m backend.core.provision (credentials sheet, 0600, outside the repository). There is no web account administration." />, <UserManagementPage />)}</ProtectedWorkspace>} />
      <Route path="/admin/users" element={<ProtectedWorkspace>{pick(<LiveUnavailable title="User Management" reason="Accounts are provisioned on the main host with python -m backend.core.provision (credentials sheet, 0600, outside the repository). There is no web account administration." />, <UserManagementPage />)}</ProtectedWorkspace>} />
      <Route path="/settings" element={<ProtectedWorkspace><SettingsPage /></ProtectedWorkspace>} />

      {/* Discontinued legacy Student & Invigilator routes fail closed through RouteGuard without exposing exam content */}
      <Route path="/student/*" element={<ProtectedWorkspace>{pick(<LiveCommandCentre />, <CommandCentrePage />)}</ProtectedWorkspace>} />
      <Route path="/invigilator/*" element={<ProtectedWorkspace>{pick(<LiveCommandCentre />, <CommandCentrePage />)}</ProtectedWorkspace>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
