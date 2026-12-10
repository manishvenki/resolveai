import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type {
  EscalationPublic,
  EscalationStatus,
  IssueResolutionPublic,
  ResolutionStatus,
} from "@resolveai/shared";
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
  Input,
  LoadingState,
  Modal,
  SuccessBanner,
  Table,
  type TableColumn,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiClientError } from "@/lib/api/client";
import {
  confirmIssueResolved,
  fetchEscalations,
  fetchIssues,
} from "@/lib/api/issues";

export function IssuesEscalationsPage() {
  const { hasPermission } = useAuth();
  const canViewAll = hasPermission("escalations:read");
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<"issues" | "escalations">(
    canViewAll ? "escalations" : "issues",
  );
  const [scopeAll, setScopeAll] = useState(canViewAll);
  const [issueStatus, setIssueStatus] = useState<ResolutionStatus | "">("");
  const [escStatus, setEscStatus] = useState<EscalationStatus | "">("");
  const [page, setPage] = useState(1);

  const [selectedEscalation, setSelectedEscalation] =
    useState<EscalationPublic | null>(null);
  const [issueToResolve, setIssueToResolve] =
    useState<IssueResolutionPublic | null>(null);
  const [resolveSummary, setResolveSummary] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const issuesQuery = useQuery({
    queryKey: ["issues", scopeAll, issueStatus, page],
    queryFn: () =>
      fetchIssues({
        scope_all: canViewAll && scopeAll,
        status: issueStatus,
        page,
        page_size: 15,
      }),
    enabled: activeTab === "issues",
    retry: 1,
  });

  const escalationsQuery = useQuery({
    queryKey: ["escalations", scopeAll, escStatus, page],
    queryFn: () =>
      fetchEscalations({
        scope_all: canViewAll && scopeAll,
        status: escStatus,
        page,
        page_size: 15,
      }),
    enabled: activeTab === "escalations",
    retry: 1,
  });

  const resolveMutation = useMutation({
    mutationFn: () =>
      confirmIssueResolved(issueToResolve!.id, resolveSummary.trim()),
    onSuccess: async () => {
      setIssueToResolve(null);
      setResolveSummary("");
      setActionError(null);
      setNotice("Confirmed issue resolution.");
      await queryClient.invalidateQueries({ queryKey: ["issues"] });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to resolve issue.",
      );
    },
  });

  const issueColumns: TableColumn<IssueResolutionPublic>[] = [
    {
      key: "category",
      header: "Category / Intent",
      render: (i) => (
        <div>
          <p className="font-mono text-xs font-medium text-white">{i.category}</p>
          <p className="font-mono text-[11px] text-[#7D8594]">{i.intent_id}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Resolution Status",
      render: (i) => (
        <Badge
          variant={
            i.status === "RESOLVED" || i.status === "CLOSED"
              ? "success"
              : i.status === "ESCALATED"
                ? "warning"
                : "accent"
          }
          className="font-mono"
        >
          {i.status}
        </Badge>
      ),
    },
    {
      key: "steps",
      header: "Steps Attempted",
      render: (i) => (
        <span className="font-mono text-xs text-[#9AA2B1]">
          {i.attempted_steps.length}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (i) => (
        <div className="flex gap-2">
          <Link to={`/conversations/${i.conversation_id}`}>
            <Button variant="secondary" size="sm">
              Transcript
            </Button>
          </Link>
          {i.status !== "RESOLVED" &&
            i.status !== "ESCALATED" &&
            i.status !== "CLOSED" && (
              <Button
                variant="primary"
                size="sm"
                onClick={() => setIssueToResolve(i)}
              >
                Mark Resolved
              </Button>
            )}
        </div>
      ),
    },
  ];

  const escColumns: TableColumn<EscalationPublic>[] = [
    {
      key: "category",
      header: "Category",
      render: (e) => (
        <div>
          <p className="font-mono text-xs font-medium text-white">
            {e.issue_category}
          </p>
          <p className="text-[11px] text-[#9AA2B1] truncate max-w-md">{e.reason}</p>
        </div>
      ),
    },
    {
      key: "priority",
      header: "Priority",
      render: (e) => (
        <Badge
          variant={
            e.priority === "urgent" || e.priority === "high" ? "danger" : "warning"
          }
          className="uppercase"
        >
          {e.priority}
        </Badge>
      ),
    },
    {
      key: "status",
      header: "Queue Status",
      render: (e) => (
        <Badge variant="info" dot>
          {e.status}
        </Badge>
      ),
    },
    {
      key: "created",
      header: "Created",
      render: (e) => (
        <span className="font-mono text-xs text-[#8D96A6]">
          {new Date(e.created_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "inspect",
      header: "Inspect",
      render: (e) => (
        <Button
          variant="secondary"
          size="sm"
          onClick={() => setSelectedEscalation(e)}
        >
          Inspect
        </Button>
      ),
    },
  ];

  const currentData =
    activeTab === "issues" ? issuesQuery.data : escalationsQuery.data;
  const currentLoading =
    activeTab === "issues" ? issuesQuery.isLoading : escalationsQuery.isLoading;
  const currentError =
    activeTab === "issues" ? issuesQuery.error : escalationsQuery.error;
  const isError =
    activeTab === "issues" ? issuesQuery.isError : escalationsQuery.isError;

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
            Issue Resolution &amp; Handoff Queue
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Issues &amp; Escalations
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Track autonomous issue states and persistent human escalation handoff records
            for support operations.
          </p>
        </div>

        <Button
          variant="secondary"
          size="md"
          leftIcon={<RefreshCw className="h-4 w-4" />}
          onClick={() =>
            activeTab === "issues"
              ? void issuesQuery.refetch()
              : void escalationsQuery.refetch()
          }
        >
          Refresh
        </Button>
      </div>

      {notice && <SuccessBanner title="Updated" message={notice} />}
      {actionError && (
        <ErrorState
          title="Operation failed"
          message={actionError}
          onRetry={() => setActionError(null)}
        />
      )}

      {/* Tabs & Filters */}
      <Card>
        <CardContent className="pt-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex gap-2">
            <Button
              variant={activeTab === "issues" ? "primary" : "secondary"}
              size="sm"
              leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
              onClick={() => {
                setPage(1);
                setActiveTab("issues");
              }}
            >
              Issue Resolutions
            </Button>
            <Button
              variant={activeTab === "escalations" ? "primary" : "secondary"}
              size="sm"
              leftIcon={<AlertTriangle className="h-3.5 w-3.5" />}
              onClick={() => {
                setPage(1);
                setActiveTab("escalations");
              }}
            >
              Escalation Records
            </Button>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {activeTab === "issues" ? (
              <select
                aria-label="Filter issue status"
                value={issueStatus}
                onChange={(e) => {
                  setPage(1);
                  setIssueStatus(e.target.value as ResolutionStatus | "");
                }}
                className="h-9 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Resolution Statuses</option>
                <option value="NEW">NEW</option>
                <option value="UNDERSTANDING">UNDERSTANDING</option>
                <option value="INVESTIGATING">INVESTIGATING</option>
                <option value="AWAITING_CUSTOMER">AWAITING_CUSTOMER</option>
                <option value="RESOLUTION_PROPOSED">RESOLUTION_PROPOSED</option>
                <option value="RESOLVED">RESOLVED</option>
                <option value="ESCALATED">ESCALATED</option>
                <option value="CLOSED">CLOSED</option>
              </select>
            ) : (
              <select
                aria-label="Filter escalation status"
                value={escStatus}
                onChange={(e) => {
                  setPage(1);
                  setEscStatus(e.target.value as EscalationStatus | "");
                }}
                className="h-9 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Queue Statuses</option>
                <option value="open">open</option>
                <option value="in_review">in_review</option>
                <option value="resolved">resolved</option>
              </select>
            )}

            {canViewAll && (
              <label className="flex items-center gap-2 text-xs text-[#D1D7E2] cursor-pointer">
                <input
                  type="checkbox"
                  checked={scopeAll}
                  onChange={(e) => {
                    setPage(1);
                    setScopeAll(e.target.checked);
                  }}
                />
                Organization-wide view
              </label>
            )}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>
            {activeTab === "issues" ? "Tracked Issues" : "Escalation Handoffs"}
          </CardTitle>
          <CardDescription>
            {currentData
              ? `Page ${currentData.page} of ${currentData.total_pages} (${currentData.total} records)`
              : "Querying persisted records"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {currentLoading ? (
            <LoadingState title="Loading records" />
          ) : isError ? (
            <ErrorState
              title="Failed to load records"
              message={
                currentError instanceof ApiClientError
                  ? currentError.message
                  : "Backend API unreachable."
              }
            />
          ) : !currentData || currentData.items.length === 0 ? (
            <EmptyState
              title="No matching records"
              description="Issues and escalations created during voice/text support appear here."
            />
          ) : (
            <>
              {activeTab === "issues" ? (
                <Table
                  columns={issueColumns}
                  data={(issuesQuery.data?.items ?? []) as IssueResolutionPublic[]}
                  rowKey={(r) => r.id}
                />
              ) : (
                <Table
                  columns={escColumns}
                  data={(escalationsQuery.data?.items ?? []) as EscalationPublic[]}
                  rowKey={(r) => r.id}
                  onRowClick={(r) => setSelectedEscalation(r)}
                />
              )}

              <div className="flex items-center justify-between pt-2 border-t border-[#1E222B]">
                <span className="text-xs text-[#8D96A6]">
                  Page {currentData.page} of {currentData.total_pages} ·{" "}
                  {currentData.total} total
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentData.page <= 1}
                    leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentData.page >= currentData.total_pages}
                    rightIcon={<ChevronRight className="h-3.5 w-3.5" />}
                    onClick={() =>
                      setPage((p) => Math.min(currentData.total_pages, p + 1))
                    }
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Escalation Details Modal */}
      <Modal
        open={selectedEscalation !== null}
        onClose={() => setSelectedEscalation(null)}
        title="Escalation Record Details"
        description={
          selectedEscalation
            ? `${selectedEscalation.issue_category} · Priority: ${selectedEscalation.priority}`
            : undefined
        }
        footer={
          selectedEscalation ? (
            <>
              {selectedEscalation.ticket_id && hasPermission("tickets:read") && (
                <Link to={`/tickets/${selectedEscalation.ticket_id}`}>
                  <Button variant="secondary" size="sm">
                    Open Support Ticket
                  </Button>
                </Link>
              )}
              <Link to={`/conversations/${selectedEscalation.conversation_id}`}>
                <Button variant="primary" size="sm">
                  Open Conversation Transcript
                </Button>
              </Link>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setSelectedEscalation(null)}
              >
                Close
              </Button>
            </>
          ) : undefined
        }
      >
        {selectedEscalation && (
          <div className="space-y-3 max-h-[60vh] overflow-y-auto pr-1 text-xs">
            <div className="rounded-lg border border-[#232730] bg-[#0F1115] p-3 space-y-1">
              <span className="text-[#8D96A6] block">Reason</span>
              <p className="text-white">{selectedEscalation.reason}</p>
            </div>
            <div className="rounded-lg border border-[#232730] bg-[#0F1115] p-3 space-y-1">
              <span className="text-[#8D96A6] block">Summary</span>
              <p className="text-[#D1D7E2]">{selectedEscalation.summary}</p>
            </div>
            {selectedEscalation.original_customer_messages.length > 0 && (
              <div>
                <span className="text-[#8D96A6] block mb-1">Customer Messages</span>
                <ul className="space-y-1 list-disc list-inside text-[#D1D7E2]">
                  {selectedEscalation.original_customer_messages.map((m, idx) => (
                    <li key={idx}>{m}</li>
                  ))}
                </ul>
              </div>
            )}
            {selectedEscalation.attempted_steps.length > 0 && (
              <div>
                <span className="text-[#8D96A6] block mb-1">Attempted Steps</span>
                <ul className="space-y-1 list-disc list-inside text-[#9AA2B1]">
                  {selectedEscalation.attempted_steps.map((s, idx) => (
                    <li key={idx}>{s}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Mark Resolved Modal */}
      <Modal
        open={issueToResolve !== null}
        onClose={() => setIssueToResolve(null)}
        title="Confirm Issue Resolution"
        description="Confirm that this issue has been resolved satisfactorily."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setIssueToResolve(null)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              isLoading={resolveMutation.isPending}
              onClick={() => resolveMutation.mutate()}
            >
              Confirm Resolved
            </Button>
          </>
        }
      >
        <Input
          label="Resolution Summary (optional)"
          value={resolveSummary}
          onChange={(e) => setResolveSummary(e.target.value)}
          placeholder="Verified steps worked"
        />
      </Modal>
    </motion.div>
  );
}
