import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  KeyRound,
  RefreshCw,
  Search,
  Shield,
  ShieldAlert,
  UserCheck,
  UserPlus,
  UserX,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import type {
  SessionSummary,
  UserAccountStatus,
  UserPublic,
  UserRole,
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
import {
  createAdminUser,
  fetchAdminUserDetail,
  fetchAdminUsers,
  revokeAdminUserSession,
  revokeAllAdminUserSessions,
  updateAdminUserProfile,
  updateAdminUserRole,
  updateAdminUserStatus,
} from "@/lib/api/admin";
import { ApiClientError } from "@/lib/api/client";

const ROLE_OPTIONS: UserRole[] = ["SUPER_ADMIN", "SUPERVISOR", "SUPPORT_AGENT"];
const STATUS_OPTIONS: UserAccountStatus[] = ["active", "suspended", "deactivated"];

function statusBadgeVariant(status: UserAccountStatus) {
  switch (status) {
    case "active":
      return "success";
    case "suspended":
      return "warning";
    case "deactivated":
      return "danger";
  }
}

export function UserManagementPage() {
  const { user: currentUser, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canCreateUsers = hasPermission("users:create");
  const canUpdateUsers = hasPermission("users:update");
  const canAssignRoles = hasPermission("roles:assign");
  const canSuspendUsers = hasPermission("users:suspend");
  const canActivateUsers = hasPermission("users:activate");
  const canRevokeSessions = hasPermission("sessions:revoke");

  // Filter & pagination state
  const [searchInput, setSearchInput] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<UserRole | "">("");
  const [statusFilter, setStatusFilter] = useState<UserAccountStatus | "">("");
  const [verifiedFilter, setVerifiedFilter] = useState<"" | "true" | "false">("");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const pageSize = 15;

  // Feedback state
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Create user modal state
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [newFullName, setNewFullName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [newRole, setNewRole] = useState<UserRole>("SUPPORT_AGENT");
  const [newVerified, setNewVerified] = useState(true);

  // User detail & lifecycle modal state
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);
  const [editFullName, setEditFullName] = useState("");
  const [pendingRoleConfirm, setPendingRoleConfirm] = useState<{
    user: UserPublic;
    targetRole: UserRole;
  } | null>(null);
  const [pendingStatusConfirm, setPendingStatusConfirm] = useState<{
    user: UserPublic;
    targetStatus: UserAccountStatus;
  } | null>(null);
  const [statusReason, setStatusReason] = useState("");
  const [pendingRevokeSession, setPendingRevokeSession] = useState<{
    userId: string;
    session: SessionSummary;
  } | null>(null);
  const [pendingRevokeAllUser, setPendingRevokeAllUser] = useState<UserPublic | null>(null);

  const usersQuery = useQuery({
    queryKey: [
      "admin-users",
      appliedSearch,
      roleFilter,
      statusFilter,
      verifiedFilter,
      sortOrder,
      page,
    ],
    queryFn: () =>
      fetchAdminUsers({
        search: appliedSearch,
        role: roleFilter,
        status: statusFilter,
        is_email_verified: verifiedFilter,
        sort_order: sortOrder,
        page,
        page_size: pageSize,
      }),
    retry: 1,
  });

  const userDetailQuery = useQuery({
    queryKey: ["admin-user-detail", selectedUserId],
    queryFn: () => fetchAdminUserDetail(selectedUserId!),
    enabled: selectedUserId !== null,
    retry: 1,
  });

  const invalidateUserViews = async () => {
    await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    await queryClient.invalidateQueries({ queryKey: ["admin-overview"] });
    if (selectedUserId) {
      await queryClient.invalidateQueries({
        queryKey: ["admin-user-detail", selectedUserId],
      });
    }
  };

  const createMutation = useMutation({
    mutationFn: createAdminUser,
    onSuccess: async (created) => {
      setCreateModalOpen(false);
      setNewFullName("");
      setNewEmail("");
      setNewPassword("");
      setNewRole("SUPPORT_AGENT");
      setNewVerified(true);
      setActionError(null);
      setNotice(`Created user account ${created.email} (${created.role}).`);
      await invalidateUserViews();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to create user.",
      );
    },
  });

  const updateProfileMutation = useMutation({
    mutationFn: ({ userId, fullName }: { userId: string; fullName: string }) =>
      updateAdminUserProfile(userId, fullName),
    onSuccess: async (updated) => {
      setActionError(null);
      setNotice(`Updated profile name for ${updated.email}.`);
      await invalidateUserViews();
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to update user details.",
      );
    },
  });

  const roleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: UserRole }) =>
      updateAdminUserRole(userId, role),
    onSuccess: async (updated) => {
      setPendingRoleConfirm(null);
      setActionError(null);
      setNotice(
        `Updated ${updated.full_name}'s role to ${updated.role} and revoked existing sessions.`,
      );
      await invalidateUserViews();
    },
    onError: (err) => {
      setPendingRoleConfirm(null);
      setNotice(null);
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to assign role.",
      );
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({
      userId,
      status,
      reason,
    }: {
      userId: string;
      status: UserAccountStatus;
      reason?: string;
    }) => updateAdminUserStatus(userId, status, reason),
    onSuccess: async (updated) => {
      setPendingStatusConfirm(null);
      setStatusReason("");
      setActionError(null);
      setNotice(`Updated ${updated.email} account status to ${updated.status}.`);
      await invalidateUserViews();
    },
    onError: (err) => {
      setPendingStatusConfirm(null);
      setNotice(null);
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to update account status.",
      );
    },
  });

  const revokeSessionMutation = useMutation({
    mutationFn: ({ userId, sessionId }: { userId: string; sessionId: string }) =>
      revokeAdminUserSession(userId, sessionId),
    onSuccess: async (res) => {
      setPendingRevokeSession(null);
      setActionError(null);
      setNotice(res.message);
      await invalidateUserViews();
    },
    onError: (err) => {
      setPendingRevokeSession(null);
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to revoke session.",
      );
    },
  });

  const revokeAllSessionsMutation = useMutation({
    mutationFn: (userId: string) => revokeAllAdminUserSessions(userId),
    onSuccess: async (res) => {
      setPendingRevokeAllUser(null);
      setActionError(null);
      setNotice(res.message);
      await invalidateUserViews();
    },
    onError: (err) => {
      setPendingRevokeAllUser(null);
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to revoke sessions.",
      );
    },
  });

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedSearch(searchInput.trim());
  };

  const handleCreateSubmit = (e: FormEvent) => {
    e.preventDefault();
    setActionError(null);
    createMutation.mutate({
      full_name: newFullName.trim(),
      email: newEmail.trim(),
      password: newPassword,
      role: newRole,
      is_email_verified: newVerified,
    });
  };

  const openUserDetail = (u: UserPublic) => {
    setEditFullName(u.full_name);
    setSelectedUserId(u.id);
  };

  const columns: TableColumn<UserPublic>[] = [
    {
      key: "user",
      header: "Account",
      render: (u) => (
        <div>
          <p className="font-medium text-white">{u.full_name}</p>
          <p className="font-mono text-xs text-[#7D8594]">{u.email}</p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (u) => (
        <Badge variant="accent" className="font-mono">
          {u.role}
        </Badge>
      ),
    },
    {
      key: "status",
      header: "Lifecycle",
      render: (u) => (
        <div className="flex flex-wrap gap-1.5">
          <Badge variant={statusBadgeVariant(u.status)} dot>
            {u.status}
          </Badge>
          <Badge variant={u.is_email_verified ? "info" : "warning"}>
            {u.is_email_verified ? "Verified" : "Unverified"}
          </Badge>
        </div>
      ),
    },
    {
      key: "created",
      header: "Created",
      render: (u) => (
        <span className="font-mono text-xs text-[#8D96A6]">
          {new Date(u.created_at).toLocaleDateString()}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Manage",
      render: (u) => (
        <Button
          variant="secondary"
          size="sm"
          onClick={(e) => {
            e.stopPropagation();
            openUserDetail(u);
          }}
        >
          Inspect
        </Button>
      ),
    },
  ];

  const detailSessionColumns: TableColumn<SessionSummary>[] = [
    {
      key: "client",
      header: "Client",
      render: (s) => (
        <span className="text-xs text-[#E5E9F0] break-all">
          {s.user_agent || "Browser session"}
        </span>
      ),
    },
    {
      key: "ip",
      header: "IP",
      render: (s) => (
        <span className="font-mono text-xs text-[#8D96A6]">{s.ip_address || "-"}</span>
      ),
    },
    {
      key: "state",
      header: "State",
      render: (s) => (
        <Badge variant={s.is_revoked ? "danger" : "success"} dot>
          {s.is_revoked ? s.revoked_reason || "revoked" : "active"}
        </Badge>
      ),
    },
    {
      key: "actions",
      header: "Action",
      render: (s) =>
        canRevokeSessions && !s.is_revoked && selectedUserId ? (
          <Button
            variant="danger"
            size="sm"
            onClick={() =>
              setPendingRevokeSession({ userId: selectedUserId, session: s })
            }
          >
            Revoke
          </Button>
        ) : (
          <span className="text-xs text-[#666F7E]">—</span>
        ),
    },
  ];

  const data = usersQuery.data;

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
            {canAssignRoles ? "SUPER_ADMIN Governance" : "Scoped Operations Directory"}
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            User &amp; Role Administration
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Search, inspect, manage account lifecycle statuses, assign RBAC roles, and
            administer active sessions with full audit logging.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="md"
            isLoading={usersQuery.isFetching}
            leftIcon={<RefreshCw className="h-4 w-4" />}
            onClick={() => void usersQuery.refetch()}
          >
            Refresh
          </Button>
          {canCreateUsers && (
            <Button
              variant="primary"
              size="md"
              leftIcon={<UserPlus className="h-4 w-4" />}
              onClick={() => {
                setActionError(null);
                setCreateModalOpen(true);
              }}
            >
              Create User
            </Button>
          )}
        </div>
      </div>

      {notice && <SuccessBanner title="Updated" message={notice} />}
      {actionError && (
        <ErrorState
          title="Administrative action rejected"
          message={actionError}
          onRetry={() => setActionError(null)}
        />
      )}

      {/* Search & Server-Side Filters */}
      <Card>
        <CardContent className="pt-5">
          <form
            onSubmit={handleSearchSubmit}
            className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
          >
            <div className="md:col-span-4">
              <label
                htmlFor="user-search"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Search Name or Email
              </label>
              <div className="relative">
                <Search className="h-4 w-4 text-[#666F7E] absolute left-3 top-2.5 pointer-events-none" />
                <input
                  id="user-search"
                  type="text"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search name or email..."
                  className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] pl-9 pr-3 text-sm text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
                />
              </div>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="role-filter"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Role
              </label>
              <select
                id="role-filter"
                value={roleFilter}
                onChange={(e) => {
                  setPage(1);
                  setRoleFilter(e.target.value as UserRole | "");
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Roles</option>
                {ROLE_OPTIONS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="status-filter"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Status
              </label>
              <select
                id="status-filter"
                value={statusFilter}
                onChange={(e) => {
                  setPage(1);
                  setStatusFilter(e.target.value as UserAccountStatus | "");
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">All Statuses</option>
                {STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="verified-filter"
                className="block text-[11px] font-medium uppercase tracking-wider text-[#8D96A6] mb-1.5"
              >
                Verification
              </label>
              <select
                id="verified-filter"
                value={verifiedFilter}
                onChange={(e) => {
                  setPage(1);
                  setVerifiedFilter(e.target.value as "" | "true" | "false");
                }}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="">Any Verification</option>
                <option value="true">Verified</option>
                <option value="false">Unverified</option>
              </select>
            </div>

            <div className="md:col-span-2 flex gap-2">
              <Button type="submit" variant="primary" size="md" className="flex-1">
                Apply
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="md"
                onClick={() => {
                  setSearchInput("");
                  setAppliedSearch("");
                  setRoleFilter("");
                  setStatusFilter("");
                  setVerifiedFilter("");
                  setSortOrder("desc");
                  setPage(1);
                }}
              >
                Reset
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Directory Table */}
      <Card>
        <CardHeader>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Shield className="h-4 w-4 text-[#FF6B2C]" />
                Registered Accounts
              </CardTitle>
              <CardDescription>
                {data
                  ? `Showing page ${data.page} of ${data.total_pages} (${data.total} total accounts)`
                  : "Server-side paginated directory"}
              </CardDescription>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <label htmlFor="sort-order" className="text-[#8D96A6]">
                Created:
              </label>
              <select
                id="sort-order"
                value={sortOrder}
                onChange={(e) => {
                  setPage(1);
                  setSortOrder(e.target.value as "asc" | "desc");
                }}
                className="rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-2.5 py-1.5 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                <option value="desc">Newest first</option>
                <option value="asc">Oldest first</option>
              </select>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {usersQuery.isLoading ? (
            <LoadingState title="Loading user directory" />
          ) : usersQuery.isError ? (
            <ErrorState
              title="Could not load users"
              message={
                usersQuery.error instanceof ApiClientError
                  ? usersQuery.error.message
                  : "Permission denied or backend unreachable."
              }
              onRetry={() => void usersQuery.refetch()}
            />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title="No matching accounts found"
              description="Try adjusting your search query or role/status filters."
            />
          ) : (
            <>
              <Table
                columns={columns}
                data={data.items}
                rowKey={(row) => row.id}
                onRowClick={(row) => openUserDetail(row)}
              />

              <div className="flex items-center justify-between pt-2 border-t border-[#1E222B]">
                <span className="text-xs text-[#8D96A6]">
                  Page {data.page} of {data.total_pages} · {data.total} users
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

      {/* Create User Modal */}
      <Modal
        open={createModalOpen}
        onClose={() => setCreateModalOpen(false)}
        title="Provision New User Account"
        description="Creates an authenticated ResolveAI account directly with audited permissions."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setCreateModalOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              type="submit"
              form="create-user-form"
              isLoading={createMutation.isPending}
            >
              Create Account
            </Button>
          </>
        }
      >
        <form id="create-user-form" onSubmit={handleCreateSubmit} className="space-y-3.5">
          <Input
            label="Full Name"
            value={newFullName}
            onChange={(e) => setNewFullName(e.target.value)}
            placeholder="Jordan Taylor"
            required
          />
          <Input
            label="Email Address"
            type="email"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            placeholder="jordan.taylor@resolveai.io"
            required
          />
          <div className="relative">
            <Input
              label="Initial Password"
              type={showNewPassword ? "text" : "password"}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Minimum 10 chars, upper, lower, digit, symbol"
              required
            />
            <button
              type="button"
              onClick={() => setShowNewPassword((prev) => !prev)}
              aria-label={showNewPassword ? "Hide password" : "Show password"}
              className="absolute right-3 top-8 text-[#8D96A6] hover:text-white cursor-pointer"
            >
              {showNewPassword ? (
                <EyeOff className="h-4 w-4" />
              ) : (
                <Eye className="h-4 w-4" />
              )}
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="new-user-role"
                className="block text-xs font-medium text-[#C7CEDB] mb-1.5"
              >
                Assigned Role
              </label>
              <select
                id="new-user-role"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value as UserRole)}
                className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
              >
                {ROLE_OPTIONS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-xs text-[#D1D7E2] cursor-pointer">
                <input
                  type="checkbox"
                  checked={newVerified}
                  onChange={(e) => setNewVerified(e.target.checked)}
                  className="rounded border-[#2C323E] bg-[#0B0C0E]"
                />
                Mark email as verified
              </label>
            </div>
          </div>
        </form>
      </Modal>

      {/* User Detail, Lifecycle & Session Administration Modal */}
      <Modal
        open={selectedUserId !== null}
        onClose={() => setSelectedUserId(null)}
        title="User Account Inspection & Lifecycle"
        description={
          userDetailQuery.data
            ? `${userDetailQuery.data.user.email} (${userDetailQuery.data.user.role})`
            : "Loading user record..."
        }
        footer={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setSelectedUserId(null)}
          >
            Close
          </Button>
        }
      >
        {userDetailQuery.isLoading ? (
          <LoadingState title="Loading user profile and sessions" />
        ) : userDetailQuery.isError ? (
          <ErrorState
            title="Could not inspect user"
            message={
              userDetailQuery.error instanceof ApiClientError
                ? userDetailQuery.error.message
                : "Permission denied or record unavailable."
            }
            onRetry={() => void userDetailQuery.refetch()}
          />
        ) : userDetailQuery.data ? (
          <div className="space-y-5 max-h-[68vh] overflow-y-auto pr-1">
            {(() => {
              const target = userDetailQuery.data.user;
              const isSelf = currentUser?.id === target.id;
              return (
                <>
                  {/* Identity Summary */}
                  <div className="rounded-xl border border-[#232730] bg-[#0F1115] p-3.5 space-y-2.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="accent" className="font-mono">
                          {target.role}
                        </Badge>
                        <Badge variant={statusBadgeVariant(target.status)} dot>
                          {target.status}
                        </Badge>
                        <Badge variant={target.is_email_verified ? "info" : "warning"}>
                          {target.is_email_verified ? "Verified" : "Unverified"}
                        </Badge>
                        {target.has_google_linked && (
                          <Badge variant="neutral">Google Linked</Badge>
                        )}
                      </div>
                      <span className="font-mono text-[11px] text-[#7D8594]">
                        {userDetailQuery.data.active_session_count} active session(s)
                      </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1 text-[11px]">
                      <div>
                        <span className="text-[#8D96A6] block">Created</span>
                        <span className="font-mono text-[#D1D7E2]">
                          {new Date(target.created_at).toLocaleString()}
                        </span>
                      </div>
                      <div>
                        <span className="text-[#8D96A6] block">Updated</span>
                        <span className="font-mono text-[#D1D7E2]">
                          {new Date(target.updated_at).toLocaleString()}
                        </span>
                      </div>
                      <div>
                        <span className="text-[#8D96A6] block">Last Login</span>
                        <span className="font-mono text-[#D1D7E2]">
                          {target.last_login_at
                            ? new Date(target.last_login_at).toLocaleString()
                            : "Never"}
                        </span>
                      </div>
                    </div>

                    {target.status_reason && (
                      <p className="text-[11px] text-[#FCD34D]">
                        Status reason: {target.status_reason}
                      </p>
                    )}
                  </div>

                  {/* Display Name Edit */}
                  {canUpdateUsers && (
                    <div className="flex flex-col sm:flex-row gap-2 items-end">
                      <div className="flex-1 w-full">
                        <Input
                          label="Display Name"
                          value={editFullName}
                          onChange={(e) => setEditFullName(e.target.value)}
                        />
                      </div>
                      <Button
                        variant="secondary"
                        size="md"
                        isLoading={updateProfileMutation.isPending}
                        onClick={() =>
                          updateProfileMutation.mutate({
                            userId: target.id,
                            fullName: editFullName.trim(),
                          })
                        }
                      >
                        Save Name
                      </Button>
                    </div>
                  )}

                  {/* Role Assignment */}
                  {canAssignRoles && (
                    <div className="rounded-xl border border-[#232730] bg-[#0F1115] p-3.5 space-y-2">
                      <p className="text-xs font-semibold text-white">Role Assignment</p>
                      <div className="flex flex-wrap items-center gap-2">
                        {ROLE_OPTIONS.map((r) => (
                          <Button
                            key={r}
                            variant={target.role === r ? "primary" : "secondary"}
                            size="sm"
                            disabled={isSelf || target.role === r}
                            onClick={() =>
                              setPendingRoleConfirm({ user: target, targetRole: r })
                            }
                          >
                            {r}
                          </Button>
                        ))}
                      </div>
                      {isSelf && (
                        <p className="text-[11px] text-[#8D96A6]">
                          Self-role modification is blocked by backend policy.
                        </p>
                      )}
                    </div>
                  )}

                  {/* Account Lifecycle Controls */}
                  {(canSuspendUsers || canActivateUsers) && (
                    <div className="rounded-xl border border-[#232730] bg-[#0F1115] p-3.5 space-y-2">
                      <p className="text-xs font-semibold text-white">
                        Account Lifecycle Controls
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {canActivateUsers && target.status !== "active" && (
                          <Button
                            variant="secondary"
                            size="sm"
                            leftIcon={<UserCheck className="h-3.5 w-3.5 text-[#6EE7B7]" />}
                            onClick={() =>
                              setPendingStatusConfirm({
                                user: target,
                                targetStatus: "active",
                              })
                            }
                          >
                            Activate Account
                          </Button>
                        )}
                        {canSuspendUsers && target.status !== "suspended" && (
                          <Button
                            variant="danger"
                            size="sm"
                            disabled={isSelf}
                            leftIcon={<ShieldAlert className="h-3.5 w-3.5" />}
                            onClick={() =>
                              setPendingStatusConfirm({
                                user: target,
                                targetStatus: "suspended",
                              })
                            }
                          >
                            Suspend Account
                          </Button>
                        )}
                        {canSuspendUsers && target.status !== "deactivated" && (
                          <Button
                            variant="danger"
                            size="sm"
                            disabled={isSelf}
                            leftIcon={<UserX className="h-3.5 w-3.5" />}
                            onClick={() =>
                              setPendingStatusConfirm({
                                user: target,
                                targetStatus: "deactivated",
                              })
                            }
                          >
                            Deactivate Account
                          </Button>
                        )}
                      </div>
                    </div>
                  )}

                  {/* Session Administration */}
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="flex items-center gap-1.5 text-xs font-semibold text-white">
                        <KeyRound className="h-3.5 w-3.5 text-[#FF6B2C]" />
                        Refresh Sessions
                      </span>
                      {canRevokeSessions &&
                        userDetailQuery.data.active_session_count > 0 && (
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={() => setPendingRevokeAllUser(target)}
                          >
                            Revoke All Sessions
                          </Button>
                        )}
                    </div>

                    <Table
                      columns={detailSessionColumns}
                      data={userDetailQuery.data.sessions}
                      rowKey={(row) => row.id}
                      emptyMessage="No recorded refresh sessions for this user."
                    />
                  </div>
                </>
              );
            })()}
          </div>
        ) : null}
      </Modal>

      {/* Confirm Role Change Modal */}
      <Modal
        open={pendingRoleConfirm !== null}
        onClose={() => setPendingRoleConfirm(null)}
        title="Confirm Role Assignment"
        description="Changing a user's RBAC role revokes all of their active sessions."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setPendingRoleConfirm(null)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              isLoading={roleMutation.isPending}
              onClick={() => {
                if (pendingRoleConfirm) {
                  roleMutation.mutate({
                    userId: pendingRoleConfirm.user.id,
                    role: pendingRoleConfirm.targetRole,
                  });
                }
              }}
            >
              Confirm Role Update
            </Button>
          </>
        }
      >
        {pendingRoleConfirm && (
          <p className="text-xs text-[#D1D7E2]">
            Change <span className="font-semibold text-white">{pendingRoleConfirm.user.email}</span>{" "}
            from <span className="font-mono">{pendingRoleConfirm.user.role}</span> to{" "}
            <span className="font-mono text-[#FF9A6C]">
              {pendingRoleConfirm.targetRole}
            </span>
            ?
          </p>
        )}
      </Modal>

      {/* Confirm Status Change Modal */}
      <Modal
        open={pendingStatusConfirm !== null}
        onClose={() => {
          setPendingStatusConfirm(null);
          setStatusReason("");
        }}
        title="Confirm Account Status Change"
        description="Suspending or deactivating an account immediately revokes active refresh sessions."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setPendingStatusConfirm(null);
                setStatusReason("");
              }}
            >
              Cancel
            </Button>
            <Button
              variant={
                pendingStatusConfirm?.targetStatus === "active" ? "primary" : "danger"
              }
              size="sm"
              isLoading={statusMutation.isPending}
              onClick={() => {
                if (pendingStatusConfirm) {
                  statusMutation.mutate({
                    userId: pendingStatusConfirm.user.id,
                    status: pendingStatusConfirm.targetStatus,
                    reason: statusReason,
                  });
                }
              }}
            >
              Confirm {pendingStatusConfirm?.targetStatus}
            </Button>
          </>
        }
      >
        {pendingStatusConfirm && (
          <div className="space-y-3">
            <p className="text-xs text-[#D1D7E2]">
              Set status of{" "}
              <span className="font-semibold text-white">
                {pendingStatusConfirm.user.email}
              </span>{" "}
              to{" "}
              <span className="font-mono text-[#FF9A6C]">
                {pendingStatusConfirm.targetStatus}
              </span>
              ?
            </p>
            <Input
              label="Audit Reason (optional)"
              value={statusReason}
              onChange={(e) => setStatusReason(e.target.value)}
              placeholder="Policy review / offboarding / restoration"
            />
          </div>
        )}
      </Modal>

      {/* Confirm Single Session Revoke Modal */}
      <Modal
        open={pendingRevokeSession !== null}
        onClose={() => setPendingRevokeSession(null)}
        title="Revoke User Session"
        description="This immediately invalidates the selected refresh token."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setPendingRevokeSession(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              isLoading={revokeSessionMutation.isPending}
              onClick={() => {
                if (pendingRevokeSession) {
                  revokeSessionMutation.mutate({
                    userId: pendingRevokeSession.userId,
                    sessionId: pendingRevokeSession.session.id,
                  });
                }
              }}
            >
              Revoke Session
            </Button>
          </>
        }
      >
        {pendingRevokeSession && (
          <p className="text-xs text-[#D1D7E2]">
            Revoke session{" "}
            <span className="font-mono">{pendingRevokeSession.session.id}</span> (
            {pendingRevokeSession.session.ip_address || "unknown IP"})?
          </p>
        )}
      </Modal>

      {/* Confirm Revoke All User Sessions Modal */}
      <Modal
        open={pendingRevokeAllUser !== null}
        onClose={() => setPendingRevokeAllUser(null)}
        title="Revoke All User Sessions"
        description="Forces immediate re-authentication across every device for this user."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setPendingRevokeAllUser(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              isLoading={revokeAllSessionsMutation.isPending}
              onClick={() => {
                if (pendingRevokeAllUser) {
                  revokeAllSessionsMutation.mutate(pendingRevokeAllUser.id);
                }
              }}
            >
              Revoke All
            </Button>
          </>
        }
      >
        {pendingRevokeAllUser && (
          <p className="text-xs text-[#D1D7E2]">
            Revoke every active refresh session for{" "}
            <span className="font-semibold text-white">
              {pendingRevokeAllUser.email}
            </span>
            ?
          </p>
        )}
      </Modal>
    </motion.div>
  );
}
