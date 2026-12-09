import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ArrowUpRight,
  Cpu,
  Database,
  FileSearch,
  KeyRound,
  RefreshCw,
  Server,
  Shield,
  Users,
  Workflow,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { HealthState, PlatformModuleContract } from "@resolveai/shared";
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
  Table,
  type TableColumn,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { fetchAdminOverview, fetchSystemRbacMatrix } from "@/lib/api/admin";
import { fetchHealthStatus, fetchSystemModules } from "@/lib/api/system";

function statusToBadge(status: HealthState | string): BadgeVariant {
  switch (status) {
    case "healthy":
      return "success";
    case "degraded":
      return "warning";
    case "unhealthy":
      return "danger";
    default:
      return "neutral";
  }
}

export function OverviewPage() {
  const { hasPermission } = useAuth();
  const [selectedModule, setSelectedModule] =
    useState<PlatformModuleContract | null>(null);
  const [rbacModalOpen, setRbacModalOpen] = useState(false);

  const canViewOverview =
    hasPermission("users:read") || hasPermission("audit:read");
  const canViewSystemRbac = hasPermission("system:read");

  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: fetchHealthStatus,
    retry: 1,
  });

  const modulesQuery = useQuery({
    queryKey: ["system-modules"],
    queryFn: fetchSystemModules,
    retry: 1,
  });

  const adminOverviewQuery = useQuery({
    queryKey: ["admin-overview"],
    queryFn: fetchAdminOverview,
    enabled: canViewOverview,
    retry: 1,
  });

  const rbacMatrixQuery = useQuery({
    queryKey: ["system-rbac-matrix"],
    queryFn: fetchSystemRbacMatrix,
    enabled: canViewSystemRbac && rbacModalOpen,
    retry: 1,
  });

  const moduleColumns: TableColumn<PlatformModuleContract>[] = [
    {
      key: "name",
      header: "Domain Module",
      render: (mod) => (
        <div>
          <p className="font-medium text-[#F5F7FA]">{mod.name}</p>
          <p className="font-mono text-xs text-[#7D8594]">{mod.route_prefix}</p>
        </div>
      ),
    },
    {
      key: "readiness",
      header: "Stage Allocation",
      render: (mod) => (
        <Badge
          variant={
            mod.readiness === "active"
              ? "success"
              : mod.readiness === "planned_stage_2"
                ? "accent"
                : "info"
          }
        >
          {mod.readiness === "active"
            ? "Active"
            : mod.readiness === "planned_stage_2"
              ? "Stage 2"
              : "Stage 3"}
        </Badge>
      ),
    },
    {
      key: "description",
      header: "Architectural Responsibility",
      render: (mod) => (
        <span className="text-xs text-[#9AA2B1]">{mod.description}</span>
      ),
    },
    {
      key: "action",
      header: "Contract",
      className: "text-right",
      render: (mod) => (
        <Button
          variant="ghost"
          size="sm"
          onClick={(e) => {
            e.stopPropagation();
            setSelectedModule(mod);
          }}
        >
          Inspect
        </Button>
      ),
    },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      className="space-y-6"
    >
      {/* Hero Banner */}
      <section className="enterprise-card rounded-2xl p-6 sm:p-8 relative overflow-hidden">
        <div
          className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-[#FF6B2C]/10 blur-3xl"
          aria-hidden="true"
        />
        <div className="relative flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-2.5 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="accent" dot>
                Phase 1 / Stage 3 — RBAC &amp; Administration
              </Badge>
              <Badge variant="neutral" className="font-mono">
                API v1 Ready
              </Badge>
            </div>
            <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-white">
              ResolveAI Platform Foundation
            </h1>
            <p className="text-sm leading-relaxed text-[#A1A9B8]">
              Enterprise monorepo architecture, provider-independent AI interfaces,
              MongoDB PyMongo Async lifecycle management, and strict security
              boundaries prepared for multilingual voice support and autonomous
              issue resolution.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Button
              variant="secondary"
              size="md"
              leftIcon={<RefreshCw className="h-4 w-4" />}
              isLoading={
                healthQuery.isFetching ||
                modulesQuery.isFetching ||
                adminOverviewQuery.isFetching
              }
              onClick={() => {
                void healthQuery.refetch();
                void modulesQuery.refetch();
                if (canViewOverview) {
                  void adminOverviewQuery.refetch();
                }
              }}
            >
              Refresh Status
            </Button>
            {canViewSystemRbac && (
              <Button
                variant="secondary"
                size="md"
                leftIcon={<KeyRound className="h-4 w-4" />}
                onClick={() => setRbacModalOpen(true)}
              >
                RBAC Matrix
              </Button>
            )}
            <Link to="/design-system">
              <Button
                variant="primary"
                size="md"
                rightIcon={<ArrowUpRight className="h-4 w-4" />}
              >
                Explore UI System
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Live Infrastructure Readiness */}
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
                  API Gateway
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
                <span className="font-mono text-[#F5F7FA]">
                  {healthQuery.data.version}
                </span>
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
                  variant={statusToBadge(
                    healthQuery.data.dependencies.database.status,
                  )}
                  dot
                >
                  {healthQuery.data.dependencies.database.status}
                </Badge>
              </div>
              <CardDescription>Native PyMongo Async driver</CardDescription>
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
              <div className="flex items-center justify-between">
                <CardTitle className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-[#FF6B2C]" />
                  AI Provider Contracts
                </CardTitle>
                <Badge variant="info">Abstractions Ready</Badge>
              </div>
              <CardDescription>Gemini, Groq Whisper &amp; Piper TTS</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {Object.values(healthQuery.data.dependencies.ai_providers).map(
                (provider) => (
                  <div
                    key={provider.provider_id}
                    className="flex items-center justify-between gap-2"
                  >
                    <span className="font-mono text-[#C7CEDB]">
                      {provider.provider_id}
                    </span>
                    <Badge variant={statusToBadge(provider.status)}>
                      {provider.status}
                    </Badge>
                  </div>
                ),
              )}
            </CardContent>
          </Card>
        </section>
      ) : null}

      {/* Architectural Guarantees */}
      <section className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-[#FF6B2C]" />
              Security Foundation
            </CardTitle>
            <CardDescription>
              Zero-secret repository posture and hardened HTTP defaults
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs text-[#A1A9B8]">
            <p>• Backend-only API secrets via Pydantic SecretStr settings</p>
            <p>• Explicit CORS allowlists rejecting wildcard credentials</p>
            <p>• Standardized error envelopes masking internal stack traces</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Workflow className="h-4 w-4 text-[#FF6B2C]" />
              Realtime &amp; Service Boundaries
            </CardTitle>
            <CardDescription>
              Clean separation between transport, services, and data layers
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs text-[#A1A9B8]">
            <p>• Versioned REST API under /api/v1 with request correlation IDs</p>
            <p>• WebSocket connection manager prepared for Stage 2 audio</p>
            <p>• Provider-independent LLM, STT, and TTS interfaces</p>
          </CardContent>
        </Card>
      </section>

      {/* Registered Domain Boundaries Table */}
      <section className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-white">
              Registered Domain Module Boundaries
            </h2>
            <p className="text-xs text-[#8D96A6]">
              Reserved service prefixes exposed by the API without placeholder logic.
            </p>
          </div>
          {modulesQuery.data && (
            <Badge variant="neutral" className="font-mono self-start sm:self-auto">
              {modulesQuery.data.modules.length} modules registered
            </Badge>
          )}
        </div>

        {modulesQuery.isLoading ? (
          <LoadingState
            title="Loading module registry"
            description="Retrieving registered API v1 boundaries..."
          />
        ) : modulesQuery.isError ? (
          <ErrorState
            title="Failed to load module registry"
            message={
              modulesQuery.error instanceof Error
                ? modulesQuery.error.message
                : "Could not retrieve module registry."
            }
            onRetry={() => void modulesQuery.refetch()}
          />
        ) : (
          <Table
            columns={moduleColumns}
            data={modulesQuery.data?.modules ?? []}
            rowKey={(row) => row.id}
            onRowClick={(row) => setSelectedModule(row)}
          />
        )}
      </section>

      {/* Administrative Organization Overview (SUPER_ADMIN / SUPERVISOR) */}
      {canViewOverview && (
        <section className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-semibold text-white">
                Organization Access &amp; Security Overview
              </h2>
              <p className="text-xs text-[#8D96A6]">
                Real-time MongoDB aggregations across user lifecycle states, RBAC roles,
                and recorded security events.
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
                  <Button variant="secondary" size="sm" leftIcon={<FileSearch className="h-3.5 w-3.5" />}>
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
                    <CardTitle className="text-sm">Recent Security Events</CardTitle>
                    <CardDescription>
                      Latest recorded authentication &amp; token security actions.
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
                              <p className="font-mono text-[#F5F7FA] truncate">
                                {evt.event_type}
                              </p>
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
                      Role updates, lifecycle changes, and session revocations.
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
                              <p className="font-mono text-[#F5F7FA] truncate">
                                {evt.event_type}
                              </p>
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

      <Modal
        open={selectedModule !== null}
        onClose={() => setSelectedModule(null)}
        title={selectedModule?.name ?? "Module Boundary"}
        description={selectedModule?.route_prefix}
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setSelectedModule(null)}>
              Close
            </Button>
            {selectedModule && (
              <Link
                to={`/modules/${selectedModule.id}`}
                onClick={() => setSelectedModule(null)}
              >
                <Button variant="primary" size="sm">
                  Open Boundary View
                </Button>
              </Link>
            )}
          </>
        }
      >
        {selectedModule && (
          <div className="space-y-3">
            <div className="flex items-center justify-between rounded-lg border border-[#232730] bg-[#0F1115] px-3.5 py-2.5">
              <span className="text-xs text-[#8D96A6]">Target Implementation</span>
              <Badge
                variant={
                  selectedModule.readiness === "active"
                    ? "success"
                    : selectedModule.readiness === "planned_stage_2"
                      ? "accent"
                      : "info"
                }
              >
                {selectedModule.readiness === "active"
                  ? "Active"
                  : selectedModule.readiness === "planned_stage_2"
                    ? "Stage 2"
                    : "Stage 3"}
              </Badge>
            </div>
            <p className="text-xs leading-relaxed text-[#C7CEDB]">
              {selectedModule.description}
            </p>
          </div>
        )}
      </Modal>
    </motion.div>
  );
}
