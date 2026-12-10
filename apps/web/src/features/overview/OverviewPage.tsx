import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  CheckCircle2,
  Cpu,
  Database,
  FileSearch,
  Headphones,
  KeyRound,
  MessageSquare,
  Mic,
  RefreshCw,
  Server,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { HealthState, ProviderHealth } from "@resolveai/shared";
import {
  Badge,
  type BadgeVariant,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  LoadingState,
  Modal,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { fetchAdminOverview, fetchSystemRbacMatrix } from "@/lib/api/admin";
import { ApiClientError } from "@/lib/api/client";
import { fetchProductOverview } from "@/lib/api/operations";
import { fetchHealthStatus, verifyAiProvidersLive } from "@/lib/api/system";

function statusToBadge(status: HealthState | string): BadgeVariant {
  switch (status) {
    case "healthy":
      return "success";
    case "configured":
      return "info";
    case "degraded":
      return "warning";
    case "unhealthy":
      return "danger";
    default:
      return "neutral";
  }
}

export function OverviewPage() {
  const { user, hasPermission } = useAuth();
  const [rbacModalOpen, setRbacModalOpen] = useState(false);
  const [liveProviders, setLiveProviders] = useState<Record<string, ProviderHealth> | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  const canViewAdminOverview = hasPermission("users:read") || hasPermission("audit:read");
  const canViewSystemRbac = hasPermission("system:read");

  const overviewQuery = useQuery({
    queryKey: ["ops", "product-overview"],
    queryFn: fetchProductOverview,
    retry: 1,
  });

  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: fetchHealthStatus,
    retry: 1,
  });

  const adminOverviewQuery = useQuery({
    queryKey: ["admin-overview"],
    queryFn: fetchAdminOverview,
    enabled: canViewAdminOverview,
    retry: 1,
  });

  const rbacMatrixQuery = useQuery({
    queryKey: ["system-rbac-matrix"],
    queryFn: fetchSystemRbacMatrix,
    enabled: canViewSystemRbac && rbacModalOpen,
    retry: 1,
  });

  const verifyProvidersMutation = useMutation({
    mutationFn: verifyAiProvidersLive,
    onSuccess: (res) => {
      setLiveProviders(res);
      setVerifyError(null);
    },
    onError: (err) => {
      setVerifyError(
        err instanceof ApiClientError ? err.message : "Live provider verification failed.",
      );
    },
  });

  const ov = overviewQuery.data;
  const providersMap =
    liveProviders ?? healthQuery.data?.dependencies.ai_providers ?? {};

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      className="space-y-6"
    >
      {/* Product Operations Header */}
      <section className="enterprise-card rounded-2xl p-6 sm:p-8 relative overflow-hidden">
        <div
          className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-[#FF6B2C]/10 blur-3xl"
          aria-hidden="true"
        />
        <div className="relative flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-2.5 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="accent" dot>
                {user?.role ?? "Workspace"}
              </Badge>
              <Badge variant="neutral" className="font-mono">
                Multilingual Support Operations
              </Badge>
            </div>
            <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-white">
              ResolveAI Operations Center
            </h1>
            <p className="text-sm leading-relaxed text-[#A1A9B8]">
              Intelligent voice support, grounded knowledge resolution, SLA-tracked human
              escalations, and live support performance metrics across your workspace.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <Button
              variant="secondary"
              size="md"
              leftIcon={<RefreshCw className="h-4 w-4" />}
              isLoading={
                overviewQuery.isFetching ||
                healthQuery.isFetching ||
                adminOverviewQuery.isFetching
              }
              onClick={() => {
                void overviewQuery.refetch();
                void healthQuery.refetch();
                if (canViewAdminOverview) {
                  void adminOverviewQuery.refetch();
                }
              }}
            >
              Refresh
            </Button>
            {canViewSystemRbac && (
              <Button
                variant="secondary"
                size="md"
                leftIcon={<KeyRound className="h-4 w-4" />}
                onClick={() => setRbacModalOpen(true)}
              >
                Role Permissions
              </Button>
            )}
            {hasPermission("conversations:write") && (
              <Link to="/voice">
                <Button variant="primary" size="md" leftIcon={<Mic className="h-4 w-4" />}>
                  Launch Voice Support
                </Button>
              </Link>
            )}
          </div>
        </div>

        {/* Role-Aware Quick Actions */}
        <div className="relative mt-6 flex flex-wrap gap-2 border-t border-[#222630] pt-4">
          {hasPermission("tickets:read") && (
            <Link to="/agent">
              <Button variant="ghost" size="sm" leftIcon={<Headphones className="h-3.5 w-3.5" />}>
                Agent Workspace
              </Button>
            </Link>
          )}
          {hasPermission("escalations:assign") && (
            <Link to="/supervisor">
              <Button variant="ghost" size="sm" leftIcon={<Activity className="h-3.5 w-3.5" />}>
                Supervisor Operations
              </Button>
            </Link>
          )}
          {hasPermission("analytics:read") && (
            <Link to="/analytics">
              <Button variant="ghost" size="sm" leftIcon={<BarChart3 className="h-3.5 w-3.5" />}>
                Support Analytics
              </Button>
            </Link>
          )}
          {hasPermission("knowledge:read") && (
            <Link to="/knowledge">
              <Button variant="ghost" size="sm" leftIcon={<Bot className="h-3.5 w-3.5" />}>
                Knowledge Base
              </Button>
            </Link>
          )}
        </div>
      </section>

      {/* Real Operational Metrics */}
      {overviewQuery.isLoading ? (
        <LoadingState
          title="Loading operational overview"
          description="Querying live conversations, support tickets, escalations, and SLA metrics..."
        />
      ) : overviewQuery.isError ? (
        <ErrorState
          title="Unable to load operational overview"
          message={
            overviewQuery.error instanceof Error
              ? overviewQuery.error.message
              : "Could not retrieve operational counts."
          }
          onRetry={() => void overviewQuery.refetch()}
        />
      ) : ov ? (
        <section className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card>
              <CardHeader>
                <CardDescription className="flex items-center gap-1.5">
                  <MessageSquare className="h-3.5 w-3.5 text-[#FF6B2C]" />
                  {ov.org_metrics_visible ? "Active Conversations (30d)" : "My Active Conversations"}
                </CardDescription>
                <CardTitle className="text-3xl font-semibold text-white">
                  {ov.org_metrics_visible ? (ov.active_conversations ?? 0) : ov.my_active_conversations}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-[#8D96A6]">
                Personal active sessions: {ov.my_active_conversations}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription className="flex items-center gap-1.5">
                  <Headphones className="h-3.5 w-3.5 text-[#FF6B2C]" />
                  {ov.org_metrics_visible ? "Support Tickets (30d)" : "Unassigned Queue"}
                </CardDescription>
                <CardTitle className="text-3xl font-semibold text-white">
                  {ov.org_metrics_visible ? (ov.total_tickets ?? 0) : (ov.unassigned_tickets ?? 0)}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-[#8D96A6]">
                {ov.org_metrics_visible
                  ? `${ov.unassigned_tickets ?? 0} unassigned · ${ov.my_open_tickets} assigned to you`
                  : `${ov.my_open_tickets} active tickets assigned to you`}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription className="flex items-center gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                  {ov.org_metrics_visible ? "Pending Escalations & SLAs" : "My Resolved Issues"}
                </CardDescription>
                <CardTitle className="text-3xl font-semibold text-white">
                  {ov.org_metrics_visible ? (ov.open_escalations ?? 0) : ov.my_resolved_issues}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-[#8D96A6]">
                {ov.org_metrics_visible
                  ? `${ov.sla_breached_count ?? 0} active SLA breaches`
                  : "Confirmed resolutions on your support threads"}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                  {ov.org_metrics_visible ? "Resolved (AI vs Human)" : "Agent Availability"}
                </CardDescription>
                <CardTitle className="text-3xl font-semibold text-white">
                  {ov.org_metrics_visible
                    ? (ov.resolved_issues ?? 0) + (ov.human_resolved_tickets ?? 0)
                    : ov.my_open_tickets}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-[#8D96A6]">
                {ov.org_metrics_visible ? (
                  <span>
                    {ov.ai_resolved_issues ?? 0} AI confirmed · {ov.human_resolved_tickets ?? 0} human tickets ·{" "}
                    {ov.available_agents_count ?? 0}/{ov.total_agents_count ?? 0} agents available
                  </span>
                ) : (
                  <Link to="/agent" className="text-[#FF9A6C] hover:underline">
                    Open Agent Queue &rarr;
                  </Link>
                )}
              </CardContent>
            </Card>
          </div>
        </section>
      ) : null}

      {/* Infrastructure & Provider Service Health */}
      {healthQuery.isLoading ? (
        <LoadingState />
      ) : healthQuery.isError ? (
        <ErrorState
          title="Backend health check unreachable"
          message={
            healthQuery.error instanceof Error
              ? healthQuery.error.message
              : "Start the FastAPI backend to inspect live dependency readiness."
          }
          onRetry={() => void healthQuery.refetch()}
        />
      ) : healthQuery.data ? (
        <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2">
                  <Server className="h-4 w-4 text-[#FF6B2C]" />
                  API Service
                </CardTitle>
                <Badge variant={statusToBadge(healthQuery.data.status)} dot>
                  {healthQuery.data.status}
                </Badge>
              </div>
              <CardDescription>
                {healthQuery.data.service} ({healthQuery.data.environment})
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-[#8D96A6]">Version</span>
                <span className="font-mono text-[#F5F7FA]">{healthQuery.data.version}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#8D96A6]">Uptime</span>
                <span className="font-mono text-[#F5F7FA]">
                  {healthQuery.data.uptime_seconds}s
                </span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2">
                  <Database className="h-4 w-4 text-[#FF6B2C]" />
                  MongoDB Atlas
                </CardTitle>
                <Badge
                  variant={statusToBadge(healthQuery.data.dependencies.database.status)}
                  dot
                >
                  {healthQuery.data.dependencies.database.status}
                </Badge>
              </div>
              <CardDescription>PyMongo Async database pool</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              <div className="flex justify-between gap-2">
                <span className="text-[#8D96A6]">Latency</span>
                <span className="font-mono text-[#F5F7FA]">
                  {healthQuery.data.dependencies.database.latency_ms != null
                    ? `${healthQuery.data.dependencies.database.latency_ms} ms`
                    : "Not connected"}
                </span>
              </div>
              <p className="text-[11px] text-[#7D8594] truncate">
                {healthQuery.data.dependencies.database.detail}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-[#FF6B2C]" />
                  Voice &amp; AI Providers
                </CardTitle>
                {canViewSystemRbac && (
                  <Button
                    variant="secondary"
                    size="sm"
                    isLoading={verifyProvidersMutation.isPending}
                    onClick={() => verifyProvidersMutation.mutate()}
                  >
                    Verify Live
                  </Button>
                )}
              </div>
              <CardDescription>Gemini LLM, Groq Whisper STT &amp; Piper TTS</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {verifyError && <p className="text-[11px] text-[#FCA5A5]">{verifyError}</p>}
              {Object.values(providersMap).length === 0 ? (
                <p className="text-[#7D8594]">No provider health records returned.</p>
              ) : (
                Object.values(providersMap).map((provider) => (
                  <div
                    key={provider.provider_id}
                    className="flex items-center justify-between gap-2"
                    title={provider.detail}
                  >
                    <span className="font-mono text-[#C7CEDB]">{provider.provider_id}</span>
                    <Badge variant={statusToBadge(provider.status)}>{provider.status}</Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </section>
      ) : null}

      {/* Administrative Organization Overview (SUPERVISOR / SUPER_ADMIN) */}
      {canViewAdminOverview && (
        <section className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-semibold text-white">
                Organization Access &amp; Security Governance
              </h2>
              <p className="text-xs text-[#8D96A6]">
                Real-time MongoDB aggregations across user lifecycle states, RBAC roles, and
                recorded security events.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {hasPermission("users:read") && (
                <Link to="/admin/users">
                  <Button variant="secondary" size="sm" leftIcon={<Users className="h-3.5 w-3.5" />}>
                    Manage Users
                  </Button>
                </Link>
              )}
              {hasPermission("audit:read") && (
                <Link to="/admin/audit-logs">
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={<FileSearch className="h-3.5 w-3.5" />}
                  >
                    View Audit Trail
                  </Button>
                </Link>
              )}
            </div>
          </div>

          {adminOverviewQuery.isLoading ? (
            <LoadingState
              title="Loading organization aggregations"
              description="Querying user statistics and recent audit trails..."
            />
          ) : adminOverviewQuery.isError ? (
            <ErrorState
              title="Failed to load administrative overview"
              message={
                adminOverviewQuery.error instanceof Error
                  ? adminOverviewQuery.error.message
                  : "Could not retrieve organization overview metrics."
              }
              onRetry={() => void adminOverviewQuery.refetch()}
            />
          ) : adminOverviewQuery.data ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle className="text-xs uppercase tracking-wider text-[#8D96A6]">
                      Total Registered Users
                    </CardTitle>
                    <p className="text-3xl font-semibold text-white">
                      {adminOverviewQuery.data.total_users}
                    </p>
                  </CardHeader>
                  <CardContent className="text-xs text-[#9AA2B1] flex justify-between">
                    <span>Verified: {adminOverviewQuery.data.verified_users}</span>
                    <span>Unverified: {adminOverviewQuery.data.unverified_users}</span>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-xs uppercase tracking-wider text-[#8D96A6]">
                      Active Accounts
                    </CardTitle>
                    <p className="text-3xl font-semibold text-[#6EE7B7]">
                      {adminOverviewQuery.data.active_users}
                    </p>
                  </CardHeader>
                  <CardContent className="text-xs text-[#9AA2B1]">
                    Permitted for authenticated API access
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-xs uppercase tracking-wider text-[#8D96A6]">
                      Suspended / Deactivated
                    </CardTitle>
                    <p className="text-3xl font-semibold text-[#FCD34D]">
                      {adminOverviewQuery.data.suspended_users +
                        adminOverviewQuery.data.deactivated_users}
                    </p>
                  </CardHeader>
                  <CardContent className="text-xs text-[#9AA2B1] flex justify-between">
                    <span>Suspended: {adminOverviewQuery.data.suspended_users}</span>
                    <span>Deactivated: {adminOverviewQuery.data.deactivated_users}</span>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-xs uppercase tracking-wider text-[#8D96A6]">
                      Users by Role
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-1.5 text-xs">
                    {Object.entries(adminOverviewQuery.data.users_by_role).map(
                      ([roleKey, count]) => (
                        <div key={roleKey} className="flex items-center justify-between">
                          <span className="font-mono text-[#B8C0CE]">{roleKey}</span>
                          <Badge variant="neutral" className="font-mono">
                            {count}
                          </Badge>
                        </div>
                      ),
                    )}
                  </CardContent>
                </Card>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm flex items-center gap-2">
                      <ShieldCheck className="h-4 w-4 text-[#FF6B2C]" />
                      Recent Security Events
                    </CardTitle>
                    <CardDescription>
                      Latest recorded authentication &amp; session security actions.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    {adminOverviewQuery.data.recent_security_events.length === 0 ? (
                      <EmptyState
                        title="No security events yet"
                        description="Events are recorded automatically as users authenticate or rotate sessions."
                      />
                    ) : (
                      <div className="space-y-2.5">
                        {adminOverviewQuery.data.recent_security_events.map((evt) => (
                          <div
                            key={evt.id}
                            className="flex items-center justify-between gap-3 rounded-lg border border-[#222630] bg-[#0F1115] px-3 py-2 text-xs"
                          >
                            <div className="min-w-0">
                              <p className="font-mono text-[#F5F7FA] truncate">{evt.event_type}</p>
                              <p className="text-[11px] text-[#7D8594]">
                                {new Date(evt.created_at).toLocaleString()}
                              </p>
                            </div>
                            <Badge
                              variant={
                                evt.outcome === "success"
                                  ? "success"
                                  : evt.outcome === "denied"
                                    ? "danger"
                                    : "warning"
                              }
                            >
                              {evt.outcome}
                            </Badge>
                          </div>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">Recent Administrative Activity</CardTitle>
                    <CardDescription>
                      Role updates, lifecycle changes, and ticket assignments.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    {adminOverviewQuery.data.recent_admin_activity.length === 0 ? (
                      <EmptyState
                        title="No administrative actions recorded"
                        description="Role updates, suspensions, and session revocations appear here."
                      />
                    ) : (
                      <div className="space-y-2.5">
                        {adminOverviewQuery.data.recent_admin_activity.map((evt) => (
                          <div
                            key={evt.id}
                            className="flex items-center justify-between gap-3 rounded-lg border border-[#222630] bg-[#0F1115] px-3 py-2 text-xs"
                          >
                            <div className="min-w-0">
                              <p className="font-mono text-[#F5F7FA] truncate">{evt.event_type}</p>
                              <p className="text-[11px] text-[#7D8594] truncate">
                                {evt.actor_role ?? "SYSTEM"} ·{" "}
                                {new Date(evt.created_at).toLocaleString()}
                              </p>
                            </div>
                            <Badge
                              variant={
                                evt.outcome === "success"
                                  ? "success"
                                  : evt.outcome === "denied"
                                    ? "danger"
                                    : "warning"
                              }
                            >
                              {evt.outcome}
                            </Badge>
                          </div>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>
              </div>
            </div>
          ) : null}
        </section>
      )}

      <Modal
        open={rbacModalOpen}
        onClose={() => setRbacModalOpen(false)}
        title="Backend RBAC Permission Matrix"
        description="Authoritative role-to-permission assignments enforced by the FastAPI security layer."
        footer={
          <Button variant="secondary" size="sm" onClick={() => setRbacModalOpen(false)}>
            Close
          </Button>
        }
      >
        {rbacMatrixQuery.isLoading ? (
          <LoadingState title="Loading RBAC matrix" />
        ) : rbacMatrixQuery.isError ? (
          <ErrorState
            title="Could not load RBAC matrix"
            message={
              rbacMatrixQuery.error instanceof Error
                ? rbacMatrixQuery.error.message
                : "Permission denied or API unavailable."
            }
            onRetry={() => void rbacMatrixQuery.refetch()}
          />
        ) : rbacMatrixQuery.data ? (
          <div className="space-y-4 max-h-[60vh] overflow-y-auto pr-1">
            {Object.entries(rbacMatrixQuery.data.role_permission_matrix).map(
              ([roleName, perms]) => (
                <div
                  key={roleName}
                  className="rounded-xl border border-[#232730] bg-[#0F1115] p-3 space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <Badge variant="accent" className="font-mono">
                      {roleName}
                    </Badge>
                    <span className="text-[11px] text-[#8D96A6]">
                      {perms.length} permissions
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {perms.map((p) => (
                      <Badge key={p} variant="neutral" className="font-mono text-[10px]">
                        {p}
                      </Badge>
                    ))}
                  </div>
                </div>
              ),
            )}
          </div>
        ) : null}
      </Modal>
    </motion.div>
  );
}
