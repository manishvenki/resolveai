import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { BarChart3, Download, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import { useState } from "react";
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
import { ApiClientError } from "@/lib/api/client";
import { downloadAnalyticsCsv, fetchAnalyticsOverview } from "@/lib/api/operations";

const WINDOW_CHOICES = [7, 30, 90, 365];

function formatSeconds(seconds: number | null): string {
  if (seconds === null) return "N/A";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.round(seconds / 60);
  if (mins < 60) return `${mins}m`;
  return `${(mins / 60).toFixed(1)}h`;
}

function BreakdownCard({
  title,
  description,
  entries,
}: {
  title: string;
  description: string;
  entries: Record<string, number>;
}) {
  const rows = Object.entries(entries).sort((a, b) => b[1] - a[1]);
  const maxVal = rows.length > 0 ? Math.max(...rows.map(([, v]) => v), 1) : 1;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <EmptyState
            title="No records in window"
            description="Metrics appear once real operational activity occurs in this period."
          />
        ) : (
          <div className="space-y-3">
            {rows.map(([label, count]) => (
              <div key={label} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-white">{label}</span>
                  <span className="font-mono text-surface-muted">{count}</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-surface-base">
                  <div
                    className="h-full rounded-full bg-accent-500 transition-all"
                    style={{ width: `${Math.max(4, Math.round((count / maxVal) * 100))}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function AnalyticsPage() {
  const [windowDays, setWindowDays] = useState(30);
  const [exportError, setExportError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const analyticsQuery = useQuery({
    queryKey: ["ops", "analytics", windowDays],
    queryFn: () => fetchAnalyticsOverview(windowDays),
  });

  const handleExportCsv = async () => {
    setExportError(null);
    setExporting(true);
    try {
      const blob = await downloadAnalyticsCsv(windowDays);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `resolveai-analytics-${windowDays}d.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err instanceof ApiClientError ? err.message : "Failed to export analytics CSV.");
    } finally {
      setExporting(false);
    }
  };

  const data = analyticsQuery.data;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="space-y-6"
    >
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-accent-400">
            <BarChart3 className="h-4 w-4" />
            Support Analytics
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-white">
            Operational &amp; AI Resolution Analytics
          </h1>
          <p className="mt-1 text-sm text-surface-muted">
            Server-aggregated counts strictly separating AI-proposed, customer-confirmed, and human-resolved outcomes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Analytics time window"
            value={windowDays}
            onChange={(e) => setWindowDays(Number(e.target.value))}
            className="rounded-lg border border-surface-border bg-surface-elevated px-3 py-2 text-sm text-white focus:border-accent-500 focus:outline-none"
          >
            {WINDOW_CHOICES.map((days) => (
              <option key={days} value={days}>
                Last {days} days
              </option>
            ))}
          </select>
          <Button
            variant="secondary"
            size="sm"
            disabled={exporting || analyticsQuery.isLoading}
            onClick={() => void handleExportCsv()}
          >
            <Download className="mr-1.5 h-4 w-4" />
            {exporting ? "Exporting..." : "Export CSV"}
          </Button>
          <Button variant="ghost" size="sm" onClick={() => void analyticsQuery.refetch()}>
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {exportError && <ErrorState message={exportError} />}

      {analyticsQuery.isLoading ? (
        <LoadingState description="Aggregating MongoDB analytics metrics..." />
      ) : analyticsQuery.isError ? (
        <ErrorState
          message={
            analyticsQuery.error instanceof ApiClientError
              ? analyticsQuery.error.message
              : "Unable to load support analytics."
          }
          onRetry={() => void analyticsQuery.refetch()}
        />
      ) : data ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardHeader>
                <CardDescription>Conversations ({data.window_days}d)</CardDescription>
                <CardTitle className="text-2xl font-semibold text-white">
                  {data.total_conversations}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-surface-muted">
                {data.active_conversations} active · {data.ended_conversations} ended ·{" "}
                {data.ai_handled_conversations} AI-handled · {data.human_escalated_conversations} human-escalated
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription>AI vs Confirmed Resolutions</CardDescription>
                <CardTitle className="flex items-center gap-2 text-2xl font-semibold text-white">
                  <Sparkles className="h-5 w-5 text-accent-400" />
                  {data.customer_confirmed_ai_resolutions_count} confirmed
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-surface-muted">
                {data.ai_proposed_resolutions_count} AI-proposed · {data.ai_generated_responses_count} AI turns ·{" "}
                {data.knowledge_retrieval_covered_turns} grounded turns
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription>Human Support Tickets</CardDescription>
                <CardTitle className="flex items-center gap-2 text-2xl font-semibold text-white">
                  <ShieldCheck className="h-5 w-5 text-emerald-400" />
                  {data.human_resolved_tickets} / {data.total_tickets} resolved
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-surface-muted">
                {data.reopened_tickets_count} reopened · Avg 1st resp: {formatSeconds(data.avg_first_response_seconds)} · Avg resolve:{" "}
                {formatSeconds(data.avg_resolution_seconds)}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardDescription>Rates &amp; Provider Reliability</CardDescription>
                <CardTitle className="text-2xl font-semibold text-white">
                  {data.conversation_resolution_rate_percent !== null
                    ? `${data.conversation_resolution_rate_percent}%`
                    : "N/A"}{" "}
                  resolved
                </CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-1.5 text-xs text-surface-muted">
                <Badge variant="neutral">
                  Escalation:{" "}
                  {data.human_escalation_rate_percent !== null
                    ? `${data.human_escalation_rate_percent}%`
                    : "N/A"}
                </Badge>
                <Badge variant={data.sla_breached_count > 0 ? "danger" : "success"}>
                  SLA met {data.sla_met_count} / breached {data.sla_breached_count}
                </Badge>
                <Badge variant={data.provider_failure_events_count > 0 ? "warning" : "neutral"}>
                  Provider failures: {data.provider_failure_events_count}
                </Badge>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <BreakdownCard
              title="Issues by Category"
              description="Distribution of detected customer support issue categories."
              entries={data.issues_by_category}
            />
            <BreakdownCard
              title="Issues by Status"
              description="Lifecycle distribution across active, resolved, and escalated issues."
              entries={data.issues_by_status}
            />
            <BreakdownCard
              title="Escalation Reasons"
              description="Top causes triggering AI-to-human handoff."
              entries={data.escalation_reasons_top}
            />
          </div>
        </>
      ) : null}
    </motion.div>
  );
}
