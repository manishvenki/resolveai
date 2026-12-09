import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ArrowUpRight,
  Cpu,
  Database,
  RefreshCw,
  Server,
  Shield,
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
  ErrorState,
  LoadingState,
  Modal,
  Table,
  type TableColumn,
} from "@/components/ui";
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
  const [selectedModule, setSelectedModule] =
    useState<PlatformModuleContract | null>(null);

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
                Phase 1 / Stage 1 — Foundation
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
              isLoading={healthQuery.isFetching || modulesQuery.isFetching}
              onClick={() => {
                void healthQuery.refetch();
                void modulesQuery.refetch();
              }}
            >
              Refresh Status
            </Button>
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
