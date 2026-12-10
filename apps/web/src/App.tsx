import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { AuditLogsPage } from "@/features/admin/AuditLogsPage";
import { UserManagementPage } from "@/features/admin/UserManagementPage";
import { ModuleBoundaryPage } from "@/features/architecture/ModuleBoundaryPage";
import { AgentWorkspacePage } from "@/features/operations/AgentWorkspacePage";
import { AnalyticsPage } from "@/features/operations/AnalyticsPage";
import { SupervisorDashboardPage } from "@/features/operations/SupervisorDashboardPage";
import { TicketDetailPage } from "@/features/operations/TicketDetailPage";
import { ConversationDetailPage } from "@/features/conversations/ConversationDetailPage";
import { ConversationsPage } from "@/features/conversations/ConversationsPage";
import { IssuesEscalationsPage } from "@/features/issues/IssuesEscalationsPage";
import { KnowledgeBasePage } from "@/features/knowledge/KnowledgeBasePage";
import { VoiceSupportPage } from "@/features/voice/VoiceSupportPage";
import { AuthProvider } from "@/features/auth/AuthContext";
import { ProtectedRoute, PublicOnlyRoute } from "@/features/auth/RouteGuards";
import { AuthCallbackPage } from "@/features/auth/pages/AuthCallbackPage";
import { ForgotPasswordPage } from "@/features/auth/pages/ForgotPasswordPage";
import { LoginPage } from "@/features/auth/pages/LoginPage";
import { RegisterPage } from "@/features/auth/pages/RegisterPage";
import { ResetPasswordPage } from "@/features/auth/pages/ResetPasswordPage";
import { UnauthorizedPage } from "@/features/auth/pages/UnauthorizedPage";
import { VerifyEmailPage } from "@/features/auth/pages/VerifyEmailPage";
import { DesignSystemPage } from "@/features/design-system/DesignSystemPage";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { ProfilePage } from "@/features/profile/ProfilePage";
import { EnvironmentPage } from "@/features/settings/EnvironmentPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

function AuthenticatedShellLayout() {
  return (
    <ProtectedRoute>
      <AppShell>
        <Outlet />
      </AppShell>
    </ProtectedRoute>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      {/* Public Auth Routes */}
      <Route
        path="/login"
        element={
          <PublicOnlyRoute>
            <LoginPage />
          </PublicOnlyRoute>
        }
      />
      <Route
        path="/register"
        element={
          <PublicOnlyRoute>
            <RegisterPage />
          </PublicOnlyRoute>
        }
      />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/auth/callback" element={<AuthCallbackPage />} />

      {/* Protected Application Routes */}
      <Route element={<AuthenticatedShellLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/design-system" element={<DesignSystemPage />} />
        <Route path="/environment" element={<EnvironmentPage />} />
        <Route path="/modules/:moduleId" element={<ModuleBoundaryPage />} />
        <Route path="/unauthorized" element={<UnauthorizedPage />} />
        <Route
          path="/voice"
          element={
            <ProtectedRoute allowedPermissions={["conversations:read"]}>
              <VoiceSupportPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/conversations"
          element={
            <ProtectedRoute allowedPermissions={["conversations:read"]}>
              <ConversationsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/conversations/:conversationId"
          element={
            <ProtectedRoute allowedPermissions={["conversations:read"]}>
              <ConversationDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/knowledge"
          element={
            <ProtectedRoute allowedPermissions={["knowledge:read"]}>
              <KnowledgeBasePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/escalations"
          element={
            <ProtectedRoute allowedPermissions={["conversations:read"]}>
              <IssuesEscalationsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/agent"
          element={
            <ProtectedRoute allowedPermissions={["tickets:read"]}>
              <AgentWorkspacePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/tickets"
          element={
            <ProtectedRoute allowedPermissions={["tickets:read"]}>
              <AgentWorkspacePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/tickets/:ticketId"
          element={
            <ProtectedRoute allowedPermissions={["tickets:read"]}>
              <TicketDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/supervisor"
          element={
            <ProtectedRoute allowedPermissions={["escalations:assign"]}>
              <SupervisorDashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/analytics"
          element={
            <ProtectedRoute allowedPermissions={["analytics:read"]}>
              <AnalyticsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/users"
          element={
            <ProtectedRoute allowedPermissions={["users:read"]}>
              <UserManagementPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/audit-logs"
          element={
            <ProtectedRoute allowedPermissions={["audit:read"]}>
              <AuditLogsPage />
            </ProtectedRoute>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </MotionConfig>
  );
}

export default App;
