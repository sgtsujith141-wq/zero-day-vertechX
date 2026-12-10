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
      <Route path="/command" element={<ProtectedWorkspace><CommandCentrePage /></ProtectedWorkspace>} />
      <Route path="/examinations" element={<ProtectedWorkspace><ExaminationsPage /></ProtectedWorkspace>} />
      <Route path="/ghostforge" element={<ProtectedWorkspace><GhostForgePage /></ProtectedWorkspace>} />
      <Route path="/fairness" element={<ProtectedWorkspace><FairnessAnalyticsPage /></ProtectedWorkspace>} />
      <Route path="/ghostledger" element={<ProtectedWorkspace><GhostLedgerPage /></ProtectedWorkspace>} />

      {/* Question Setter */}
      <Route path="/setter" element={<ProtectedWorkspace><PaperSetterPage section="overview" /></ProtectedWorkspace>} />
      <Route path="/setter/new" element={<ProtectedWorkspace><PaperSetterPage section="new" /></ProtectedWorkspace>} />
      <Route path="/setter/questions" element={<ProtectedWorkspace><PaperSetterPage section="questions" /></ProtectedWorkspace>} />
      <Route path="/setter/review" element={<ProtectedWorkspace><PaperSetterPage section="review" /></ProtectedWorkspace>} />

      {/* Exam Trustee */}
      <Route path="/trustee" element={<ProtectedWorkspace><TrusteeQuorumPage section="overview" /></ProtectedWorkspace>} />
      <Route path="/trustee/authorize" element={<ProtectedWorkspace><TrusteeQuorumPage section="authorize" /></ProtectedWorkspace>} />
      <Route path="/trustee/status" element={<ProtectedWorkspace><TrusteeQuorumPage section="status" /></ProtectedWorkspace>} />
      <Route path="/trustee/history" element={<ProtectedWorkspace><TrusteeQuorumPage section="history" /></ProtectedWorkspace>} />

      {/* Centre Superintendent & Release */}
      <Route path="/centres" element={<ProtectedWorkspace><CentreMonitoringPage /></ProtectedWorkspace>} />
      <Route path="/centre/selection" element={<ProtectedWorkspace><CentreSelectionPage /></ProtectedWorkspace>} />
      <Route path="/centre/packages" element={<ProtectedWorkspace><CentrePackagesPage /></ProtectedWorkspace>} />
      <Route path="/centre/candidates" element={<ProtectedWorkspace><CentreCandidatesPage /></ProtectedWorkspace>} />
      <Route path="/centre/offline" element={<ProtectedWorkspace><CentreOfflinePage /></ProtectedWorkspace>} />
      <Route path="/release" element={<ProtectedWorkspace><SecureReleasePage /></ProtectedWorkspace>} />

      {/* Investigator (consolidated forensics, assurance & diagnostics) */}
      <Route path="/investigator" element={<ProtectedWorkspace><SecurityOperationsPage /></ProtectedWorkspace>} />
      <Route path="/security-ops" element={<ProtectedWorkspace><SecurityOperationsPage /></ProtectedWorkspace>} />
      <Route path="/investigator/evidence" element={<ProtectedWorkspace><EvidenceVaultPage /></ProtectedWorkspace>} />
      <Route path="/investigator/response" element={<ProtectedWorkspace><GhostResponsePage /></ProtectedWorkspace>} />
      <Route path="/ghosttrace" element={<ProtectedWorkspace><GhostTracePage /></ProtectedWorkspace>} />
      <Route path="/incidents" element={<ProtectedWorkspace><IncidentsPage /></ProtectedWorkspace>} />

      {/* Restored Isolated Candidate Examination Portal */}
      <Route path="/candidate/instructions" element={<ProtectedCandidateWorkspace><CandidateExamPage stage="instructions" /></ProtectedCandidateWorkspace>} />
      <Route path="/candidate/exam" element={<ProtectedCandidateWorkspace><CandidateExamPage stage="exam" /></ProtectedCandidateWorkspace>} />
      <Route path="/candidate/submit" element={<ProtectedCandidateWorkspace><CandidateExamPage stage="submit" /></ProtectedCandidateWorkspace>} />
      <Route path="/candidate/complete" element={<ProtectedCandidateWorkspace><CandidateExamPage stage="complete" /></ProtectedCandidateWorkspace>} />

      {/* Assurance, Shared & Maintenance */}
      <Route path="/identity" element={<ProtectedWorkspace><GhostIdWorkspace /></ProtectedWorkspace>} />
      <Route path="/ghostoptics" element={<ProtectedWorkspace><GhostOpticsLabPage /></ProtectedWorkspace>} />
      <Route path="/ghostmark" element={<ProtectedWorkspace><GhostMarkPage /></ProtectedWorkspace>} />
      <Route path="/audit" element={<ProtectedWorkspace><AuditTrailPage /></ProtectedWorkspace>} />
      <Route path="/compliance" element={<ProtectedWorkspace><CompliancePage /></ProtectedWorkspace>} />
      <Route path="/diagnostics" element={<ProtectedWorkspace><DiagnosticsPage /></ProtectedWorkspace>} />
      <Route path="/maintenance/admin" element={<ProtectedWorkspace><UserManagementPage /></ProtectedWorkspace>} />
      <Route path="/admin/users" element={<ProtectedWorkspace><UserManagementPage /></ProtectedWorkspace>} />
      <Route path="/settings" element={<ProtectedWorkspace><SettingsPage /></ProtectedWorkspace>} />

      {/* Discontinued legacy Student & Invigilator routes fail closed through RouteGuard without exposing exam content */}
      <Route path="/student/*" element={<ProtectedWorkspace><CommandCentrePage /></ProtectedWorkspace>} />
      <Route path="/invigilator/*" element={<ProtectedWorkspace><CommandCentrePage /></ProtectedWorkspace>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
