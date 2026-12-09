import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  FileSearch,
  RefreshCw,
  Search,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import type { AuditEventPublic, AuditOutcome } from "@resolveai/shared";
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
  Modal,
  Table,
  type TableColumn,
} from "@/components/ui";
import { fetchAuditLogs } from "@/lib/api/admin";
import { ApiClientError } from "@/lib/api/client";

function outcomeVariant(outcome: AuditOutcome) {
  switch (outcome) {
    case "success":
      return "success";
    case "failure":
      return "warning";
    case "denied":
      return "danger";
  }
}

export function AuditLogsPage() {
  const [searchInput, setSearchInput] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [eventTypeInput, setEventTypeInput] = useState("");
  const [appliedEventType, setAppliedEventType] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState<AuditOutcome | "">("");
  const [actorFilter, setActorFilter] = useState("");
  const [appliedActor, setAppliedActor] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [selectedEvent, setSelectedEvent] = useState<AuditEventPublic | null>(null);

  const logsQuery = useQuery({
    queryKey: [
      "admin-audit-logs",
      appliedSearch,
      appliedEventType,
      outcomeFilter,
      appliedActor,
      dateFrom,
      dateTo,
      page,
    ],
    queryFn: () =>
      fetchAuditLogs({
        search: appliedSearch,
        event_type: appliedEventType,
        outcome: outcomeFilter,
        actor_user_id: appliedActor,
        date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
        date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
        page,
        page_size: pageSize,
      }),
    retry: 1,
  });

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedSearch(searchInput.trim());
    setAppliedEventType(eventTypeInput.trim());
    setAppliedActor(actorFilter.trim());
  };

  const columns: TableColumn<AuditEventPublic>[] = [
    {
      key: "timestamp",
      header: "Timestamp (UTC)",
      render: (evt) => (
        <span className="font-mono text-xs text-[#9AA2B1]">
          {new Date(evt.created_at).toISOString().replace("T", " ").slice(0, 19)}
        </span>
      ),
    },
    {
      key: "event",
      header: "Event Type",
      render: (evt) => (
        <span className="font-mono text-xs font-medium text-white">
          {evt.event_type}
        </span>
      ),
    },
    {
      key: "outcome",
      header: "Outcome",
      render: (evt) => (
        <Badge variant={outcomeVariant(evt.outcome)} dot>
          {evt.outcome}
        </Badge>
      ),
    },
    {
      key: "actor",
      header: "Actor",
      render: (evt) => (
        <div className="text-xs">
          <p className="font-mono text-[#D1D7E2]">
            {evt.actor_user_id ? evt.actor_user_id.slice(0, 12) : "anonymous"}
          </p>
          {evt.actor_role && (
            <p className="font-mono text-[10px] text-[#7D8594]">{evt.actor_role}</p>
          )}
        </div>
      ),
    },
    {
      key: "target",
      header: "Target User",
      render: (evt) => (
        <span className="font-mono text-xs text-[#8D96A6]">
          {evt.target_user_id ? evt.target_user_id.slice(0, 12) : "-"}
        </span>
      ),
    },
    {
      key: "inspect",
      header: "Details",
      render: (evt) => (
        <Button
          variant="secondary"
          size="sm"
          onClick={(e) => {
            e.stopPropagation();
            setSelectedEvent(evt);
          }}
        >
          Inspect
        </Button>
      ),
    },
  ];

  const data = logsQuery.data;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <Badge variant="accent" dot>
            Append-Only Security Trail
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Security Audit Logs
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Inspect authentication outcomes, token replay detections, role assignments,
            and administrative actions without credential exposure.
          </p>
        </div>

        <Button
          variant="secondary"
          size="md"
          isLoading={logsQuery.isFetching}
          leftIcon={<RefreshCw className="h-4 w-4" />}
          onClick={() => void logsQuery.refetch()}
        >
          Refresh Logs
        </Button>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="pt-5">
          <form
            onSubmit={handleFilterSubmit}
            className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
          >
            <div className="md:col-span-3">
              <label
                htmlFor="audit-search"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Search ID / Request
              </label>
              <div className="relative">
                <Search className="h-4 w-4 text-[#666F7E] absolute left-3 top-2.5 pointer-events-none" />
                <input
                  id="audit-search"
                  type="text"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Request ID, event, user ID..."
                  className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] pl-9 pr-3 text-sm text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
                />
              </div>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="audit-event-type"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Event Type
              </label>
              <input
                id="audit-event-type"
                type="text"
                value={eventTypeInput}
                onChange={(e) => setEventTypeInput(e.target.value)}
                placeholder="e.g. LOGIN"
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
              />
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="audit-outcome"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Outcome
              </label>
              <select
                id="audit-outcome"
                value={outcomeFilter}
                onChange={(e) => {
                  setPage(1);
                  setOutcomeFilter(e.target.value as AuditOutcome | "");
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Outcomes</option>
                <option value="success">success</option>
                <option value="failure">failure</option>
                <option value="denied">denied</option>
              </select>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="audit-actor"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Actor User ID
              </label>
              <input
                id="audit-actor"
                type="text"
                value={actorFilter}
                onChange={(e) => setActorFilter(e.target.value)}
                placeholder="Actor UUID"
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
              />
            </div>

            <div className="md:col-span-3 flex gap-2">
              <Button type="submit" variant="primary" size="md" className="flex-1">
                Filter
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="md"
                onClick={() => {
                  setSearchInput("");
                  setAppliedSearch("");
                  setEventTypeInput("");
                  setAppliedEventType("");
                  setOutcomeFilter("");
                  setActorFilter("");
                  setAppliedActor("");
                  setDateFrom("");
                  setDateTo("");
                  setPage(1);
                }}
              >
                Reset
              </Button>
            </div>

            <div className="md:col-span-3">
              <label
                htmlFor="audit-date-from"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Date From (Local)
              </label>
              <input
                id="audit-date-from"
                type="datetime-local"
                value={dateFrom}
                onChange={(e) => {
                  setPage(1);
                  setDateFrom(e.target.value);
                }}
                className="w-full h-9 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              />
            </div>

            <div className="md:col-span-3">
              <label
                htmlFor="audit-date-to"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Date To (Local)
              </label>
              <input
                id="audit-date-to"
                type="datetime-local"
                value={dateTo}
                onChange={(e) => {
                  setPage(1);
                  setDateTo(e.target.value);
                }}
                className="w-full h-9 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              />
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Audit Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileSearch className="h-4 w-4 text-[#FF6B2C]" />
            Recorded Events
          </CardTitle>
          <CardDescription>
            {data
              ? `Showing page ${data.page} of ${data.total_pages} (${data.total} audit entries)`
              : "Querying security_audit_logs collection"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {logsQuery.isLoading ? (
            <LoadingState title="Loading audit logs" />
          ) : logsQuery.isError ? (
            <ErrorState
              title="Could not load audit trail"
              message={
                logsQuery.error instanceof ApiClientError
                  ? logsQuery.error.message
                  : "Permission denied or backend unreachable."
              }
              onRetry={() => void logsQuery.refetch()}
            />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title="No matching audit events"
              description="Adjust filters or wait for new security events to be recorded."
            />
          ) : (
            <>
              <Table
                columns={columns}
                data={data.items}
                rowKey={(row) => row.id}
                onRowClick={(row) => setSelectedEvent(row)}
              />

              <div className="flex items-center justify-between pt-2 border-t border-[#1E222B]">
                <span className="text-xs text-[#8D96A6]">
                  Page {data.page} of {data.total_pages} · {data.total} events
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={data.page <= 1}
                    leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={data.page >= data.total_pages}
                    rightIcon={<ChevronRight className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Event Details Modal */}
      <Modal
        open={selectedEvent !== null}
        onClose={() => setSelectedEvent(null)}
        title={selectedEvent?.event_type ?? "Audit Event"}
        description={
          selectedEvent
            ? `${new Date(selectedEvent.created_at).toISOString()} · Request ${selectedEvent.request_id}`
            : undefined
        }
        footer={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setSelectedEvent(null)}
          >
            Close
          </Button>
        }
      >
        {selectedEvent && (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 rounded-lg border border-[#232730] bg-[#0F1115] p-3">
              <div>
                <span className="text-[#8D96A6] block">Outcome</span>
                <Badge variant={outcomeVariant(selectedEvent.outcome)} dot>
                  {selectedEvent.outcome}
                </Badge>
              </div>
              <div>
                <span className="text-[#8D96A6] block">Client IP</span>
                <span className="font-mono text-[#D1D7E2]">
                  {selectedEvent.ip_address || "-"}
                </span>
              </div>
              <div>
                <span className="text-[#8D96A6] block">Actor User ID</span>
                <span className="font-mono text-[#D1D7E2] break-all">
                  {selectedEvent.actor_user_id || "anonymous"}
                </span>
              </div>
              <div>
                <span className="text-[#8D96A6] block">Target User ID</span>
                <span className="font-mono text-[#D1D7E2] break-all">
                  {selectedEvent.target_user_id || "-"}
                </span>
              </div>
            </div>

            <div>
              <span className="text-[#8D96A6] block mb-1">Sanitized Metadata</span>
              <pre className="rounded-lg border border-[#232730] bg-[#0B0C0E] p-3 font-mono text-[11px] text-[#C7CEDB] overflow-x-auto">
                {JSON.stringify(selectedEvent.metadata, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </Modal>
    </motion.div>
  );
}
