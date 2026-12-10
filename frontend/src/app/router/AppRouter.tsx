import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/app/layouts/AppShell'
import { UserManagementPage } from '@/features/administration/UserManagementPage'
import { AuditTrailPage } from '@/features/audit/AuditTrailPage'
import { LoginPortalPage } from '@/features/auth/LoginPortalPage'
import { CentreMonitoringPage } from '@/features/centres/CentreMonitoringPage'
import { CompliancePage } from '@/features/compliance/CompliancePage'
import { CommandCentrePage } from '@/features/dashboard/CommandCentrePage'
import { DiagnosticsPage } from '@/features/diagnostics/DiagnosticsPage'
import { FairnessAnalyticsPage } from '@/features/fairness/FairnessAnalyticsPage'
import { GhostForgePage } from '@/features/ghostforge/GhostForgePage'
import { PaperSetterPage } from '@/features/ghostforge/PaperSetterPage'
import { GhostMarkPage } from '@/features/ghostmark/GhostMarkPage'
import { GhostOpticsLabPage } from '@/features/ghostoptics/GhostOpticsLabPage'
import { GhostTracePage } from '@/features/ghosttrace/GhostTracePage'
import { GhostIdWorkspace } from '@/features/identity/GhostIdWorkspace'
import { IncidentsPage } from '@/features/incidents/IncidentsPage'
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

      <Route path="/command" element={<ProtectedWorkspace><CommandCentrePage /></ProtectedWorkspace>} />
      <Route path="/security-ops" element={<ProtectedWorkspace><SecurityOperationsPage /></ProtectedWorkspace>} />
      <Route path="/ghostforge" element={<ProtectedWorkspace><GhostForgePage /></ProtectedWorkspace>} />
      <Route path="/fairness" element={<ProtectedWorkspace><FairnessAnalyticsPage /></ProtectedWorkspace>} />
      <Route path="/setter" element={<ProtectedWorkspace><PaperSetterPage /></ProtectedWorkspace>} />
      <Route path="/trustee" element={<ProtectedWorkspace><TrusteeQuorumPage /></ProtectedWorkspace>} />
      <Route path="/release" element={<ProtectedWorkspace><SecureReleasePage /></ProtectedWorkspace>} />
      <Route path="/centres" element={<ProtectedWorkspace><CentreMonitoringPage /></ProtectedWorkspace>} />
      <Route path="/identity" element={<ProtectedWorkspace><GhostIdWorkspace /></ProtectedWorkspace>} />
      <Route path="/incidents" element={<ProtectedWorkspace><IncidentsPage /></ProtectedWorkspace>} />
      <Route path="/ghosttrace" element={<ProtectedWorkspace><GhostTracePage /></ProtectedWorkspace>} />
      <Route path="/ghostoptics" element={<ProtectedWorkspace><GhostOpticsLabPage /></ProtectedWorkspace>} />
      <Route path="/ghostmark" element={<ProtectedWorkspace><GhostMarkPage /></ProtectedWorkspace>} />
      <Route path="/audit" element={<ProtectedWorkspace><AuditTrailPage /></ProtectedWorkspace>} />
      <Route path="/compliance" element={<ProtectedWorkspace><CompliancePage /></ProtectedWorkspace>} />
      <Route path="/admin/users" element={<ProtectedWorkspace><UserManagementPage /></ProtectedWorkspace>} />
      <Route path="/diagnostics" element={<ProtectedWorkspace><DiagnosticsPage /></ProtectedWorkspace>} />
      <Route path="/settings" element={<ProtectedWorkspace><SettingsPage /></ProtectedWorkspace>} />

      {/* Discontinued student & invigilator routes fail closed through RouteGuard without exposing exam content */}
      <Route path="/student/*" element={<ProtectedWorkspace><CommandCentrePage /></ProtectedWorkspace>} />
      <Route path="/invigilator/*" element={<ProtectedWorkspace><CommandCentrePage /></ProtectedWorkspace>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
