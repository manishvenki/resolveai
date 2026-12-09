import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowLeft, Lock } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import type { PlatformModuleId } from "@resolveai/shared";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/ui";
import { fetchModuleBoundary } from "@/lib/api/system";

const VALID_MODULE_IDS = new Set<PlatformModuleId>([
  "auth",
  "calls",
  "translation",
  "agents",
  "resolution",
  "customers",
  "tickets",
  "knowledge",
  "analytics",
]);

export function ModuleBoundaryPage() {
  const { moduleId } = useParams<{ moduleId: string }>();
  const isValid = Boolean(moduleId && VALID_MODULE_IDS.has(moduleId as PlatformModuleId));

  const boundaryQuery = useQuery({
    queryKey: ["module-boundary", moduleId],
    queryFn: () => fetchModuleBoundary(moduleId as PlatformModuleId),
    enabled: isValid,
    retry: 1,
  });

  if (!isValid) {
    return (
      <EmptyState
        title="Unknown domain module"
        description="The requested module identifier is not registered in ResolveAI."
        action={
          <Link to="/">
            <Button variant="secondary" size="sm" leftIcon={<ArrowLeft className="h-4 w-4" />}>
              Back to Overview
            </Button>
          </Link>
        }
      />
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-5"
    >
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-[#9AA2B1] hover:text-white"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Architecture Overview
      </Link>

      {boundaryQuery.isLoading ? (
        <LoadingState title="Loading module boundary" />
      ) : boundaryQuery.isError ? (
        <ErrorState
          title="Could not query module boundary"
          message={
            boundaryQuery.error instanceof Error
              ? boundaryQuery.error.message
              : "Backend API is unreachable."
          }
          onRetry={() => void boundaryQuery.refetch()}
        />
      ) : boundaryQuery.data ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle className="text-lg">
                  {boundaryQuery.data.module.name}
                </CardTitle>
                <CardDescription className="font-mono mt-0.5">
                  {boundaryQuery.data.module.route_prefix}
                </CardDescription>
              </div>
              <Badge
                variant={
                  boundaryQuery.data.module.readiness === "active"
                    ? "success"
                    : boundaryQuery.data.module.readiness === "planned_stage_2"
                      ? "accent"
                      : "info"
                }
              >
                {boundaryQuery.data.module.readiness === "active"
                  ? "Active (Stage 2)"
                  : boundaryQuery.data.module.readiness === "planned_stage_2"
                    ? "Scheduled for Stage 2"
                    : "Scheduled for Stage 3"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm leading-relaxed text-[#C7CEDB]">
              {boundaryQuery.data.module.description}
            </p>
            <div className="rounded-xl border border-[#232730] bg-[#0F1115] p-4 flex items-start gap-3">
              <Lock className="h-4 w-4 text-[#FF6B2C] shrink-0 mt-0.5" />
              <div className="space-y-1">
                <p className="text-xs font-medium text-[#F5F7FA]">
                  Stage 1 Boundary Reserved (Status: {boundaryQuery.data.status})
                </p>
                <p className="text-xs text-[#8D96A6] leading-relaxed">
                  Route namespace, OpenAPI grouping, and frontend feature boundary are
                  established. Operational workflows and AI execution will be
                  implemented in subsequent stages without fake placeholder data.
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </motion.div>
  );
}
