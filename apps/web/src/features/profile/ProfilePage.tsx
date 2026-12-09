import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { KeyRound, LogOut, ShieldCheck, Trash2, UserCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  SuccessBanner,
  Table,
  type TableColumn,
} from "@/components/ui";
import type { SessionSummary, UserAccountStatus } from "@resolveai/shared";
import { useAuth } from "@/features/auth/AuthContext";
import {
  fetchActiveSessions,
  revokeOwnSession,
  updateCurrentProfile,
} from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

function accountStatusVariant(status: UserAccountStatus) {
  switch (status) {
    case "active":
      return "success";
    case "suspended":
      return "warning";
    case "deactivated":
      return "danger";
  }
}

export function ProfilePage() {
  const { user, refreshUser, logoutAll } = useAuth();
  const queryClient = useQueryClient();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [profileMessage, setProfileMessage] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [sessionToRevoke, setSessionToRevoke] = useState<SessionSummary | null>(null);
  const [confirmLogoutAllOpen, setConfirmLogoutAllOpen] = useState(false);
  const [isRevokingAll, setIsRevokingAll] = useState(false);

  const sessionsQuery = useQuery({
    queryKey: ["auth-sessions"],
    queryFn: fetchActiveSessions,
    retry: 1,
  });

  const updateMutation = useMutation({
    mutationFn: (name: string) => updateCurrentProfile(name),
    onSuccess: async () => {
      await refreshUser();
      setProfileError(null);
      setProfileMessage("Profile details updated.");
    },
    onError: (err) => {
      setProfileMessage(null);
      setProfileError(
        err instanceof ApiClientError ? err.message : "Failed to update profile.",
      );
    },
  });

  const handleSaveProfile = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setProfileMessage(null);
    setProfileError(null);
    if (fullName.trim().length < 2) {
      setProfileError("Full name must contain at least 2 characters.");
      return;
    }
    updateMutation.mutate(fullName.trim());
  };

  const revokeSessionMutation = useMutation({
    mutationFn: (sessionId: string) => revokeOwnSession(sessionId),
    onSuccess: async (res) => {
      setSessionToRevoke(null);
      setSessionError(null);
      setSessionNotice(res.message);
      await queryClient.invalidateQueries({ queryKey: ["auth-sessions"] });
    },
    onError: (err) => {
      setSessionToRevoke(null);
      setSessionNotice(null);
      setSessionError(
        err instanceof ApiClientError ? err.message : "Failed to revoke session.",
      );
    },
  });

  const handleLogoutAll = async () => {
    setIsRevokingAll(true);
    try {
      await logoutAll();
    } finally {
      setIsRevokingAll(false);
      setConfirmLogoutAllOpen(false);
    }
  };

  const sessionColumns: TableColumn<SessionSummary>[] = [
    {
      key: "device",
      header: "Client / User Agent",
      render: (s) => (
        <span className="text-xs text-[#E5E9F0] break-all">
          {s.user_agent || "Browser session"}
        </span>
      ),
    },
    {
      key: "ip",
      header: "IP Address",
      render: (s) => (
        <span className="font-mono text-xs text-[#9AA2B1]">{s.ip_address || "-"}</span>
      ),
    },
    {
      key: "last_used",
      header: "Last Active",
      render: (s) => (
        <span className="font-mono text-xs text-[#9AA2B1]">
          {new Date(s.last_used_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "expires",
      header: "Expires",
      render: (s) => (
        <span className="font-mono text-xs text-[#7D8594]">
          {new Date(s.expires_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Action",
      render: (s) => (
        <Button
          variant="ghost"
          size="sm"
          leftIcon={<Trash2 className="h-3.5 w-3.5 text-[#FCA5A5]" />}
          onClick={() => setSessionToRevoke(s)}
        >
          Revoke
        </Button>
      ),
    },
  ];

  if (!user) return null;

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
            Authenticated Account
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Profile &amp; Session Security
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Manage your account identity, RBAC permissions, and active refresh sessions.
          </p>
        </div>

        <Button
          variant="danger"
          size="md"
          isLoading={isRevokingAll}
          leftIcon={<LogOut className="h-4 w-4" />}
          onClick={() => setConfirmLogoutAllOpen(true)}
        >
          Sign Out All Devices
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-[#FF6B2C]" />
              Account Identity
            </CardTitle>
            <CardDescription>
              Email verification and role assignments are managed strictly by the backend.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {profileMessage && (
              <SuccessBanner title="Saved" message={profileMessage} />
            )}
            {profileError && (
              <ErrorState title="Update failed" message={profileError} />
            )}

            <form onSubmit={handleSaveProfile} className="space-y-4">
              <Input
                label="Full name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
              <Input
                label="Email address"
                value={user.email}
                disabled
                hint="Primary identifier cannot be modified from self-service profile."
              />
              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={updateMutation.isPending}
              >
                Save Changes
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#FF6B2C]" />
              Access Control &amp; Status
            </CardTitle>
            <CardDescription>
              Backend-enforced role and permission matrix.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Assigned Role</span>
              <Badge variant="accent" className="font-mono">
                {user.role}
              </Badge>
            </div>
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Email Verification</span>
              <Badge variant={user.is_email_verified ? "success" : "warning"} dot>
                {user.is_email_verified ? "Verified" : "Pending"}
              </Badge>
            </div>
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Account Status</span>
              <Badge variant={accountStatusVariant(user.status)} dot>
                {user.status}
              </Badge>
            </div>
            {user.status_reason && (
              <div className="rounded-lg border border-[#F59E0B]/25 bg-[#F59E0B]/10 px-3 py-2 text-[11px] text-[#FCD34D]">
                Status note: {user.status_reason}
              </div>
            )}
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Google OAuth Link</span>
              <Badge variant={user.has_google_linked ? "info" : "neutral"}>
                {user.has_google_linked ? "Linked" : "Not linked"}
              </Badge>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 border-b border-[#1E222B] pb-2.5 text-[11px]">
              <div>
                <span className="text-[#8D96A6] block">Created</span>
                <span className="font-mono text-[#D1D7E2]">
                  {new Date(user.created_at).toLocaleString()}
                </span>
              </div>
              <div>
                <span className="text-[#8D96A6] block">Last Login</span>
                <span className="font-mono text-[#D1D7E2]">
                  {user.last_login_at
                    ? new Date(user.last_login_at).toLocaleString()
                    : "N/A"}
                </span>
              </div>
            </div>
            <div className="space-y-2">
              <span className="text-[#8D96A6] block">Effective Permissions</span>
              <div className="flex flex-wrap gap-1.5">
                {user.permissions.map((perm) => (
                  <Badge key={perm} variant="neutral" className="font-mono text-[10px]">
                    {perm}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-[#FF6B2C]" />
          <h2 className="text-base font-semibold text-white">Active Refresh Sessions</h2>
        </div>

        {sessionNotice && (
          <SuccessBanner title="Session updated" message={sessionNotice} />
        )}
        {sessionError && (
          <ErrorState
            title="Session revocation failed"
            message={sessionError}
            onRetry={() => setSessionError(null)}
          />
        )}

        {sessionsQuery.isLoading ? (
          <LoadingState title="Loading active sessions" />
        ) : sessionsQuery.isError ? (
          <ErrorState
            title="Could not load sessions"
            message={
              sessionsQuery.error instanceof Error
                ? sessionsQuery.error.message
                : "Failed to retrieve session history."
            }
            onRetry={() => void sessionsQuery.refetch()}
          />
        ) : (
          <Table
            columns={sessionColumns}
            data={sessionsQuery.data ?? []}
            rowKey={(row) => row.id}
            emptyMessage="No active refresh sessions found."
          />
        )}
      </section>

      <Modal
        open={sessionToRevoke !== null}
        onClose={() => setSessionToRevoke(null)}
        title="Revoke Refresh Session"
        description="This immediately invalidates the refresh token for this device session."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setSessionToRevoke(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              isLoading={revokeSessionMutation.isPending}
              onClick={() => {
                if (sessionToRevoke) {
                  revokeSessionMutation.mutate(sessionToRevoke.id);
                }
              }}
            >
              Confirm Revocation
            </Button>
          </>
        }
      >
        {sessionToRevoke && (
          <div className="space-y-2 text-xs text-[#C7CEDB]">
            <p>Client: {sessionToRevoke.user_agent || "Browser session"}</p>
            <p className="font-mono text-[#8D96A6]">
              IP: {sessionToRevoke.ip_address || "-"}
            </p>
          </div>
        )}
      </Modal>

      <Modal
        open={confirmLogoutAllOpen}
        onClose={() => setConfirmLogoutAllOpen(false)}
        title="Sign Out All Devices"
        description="All active sessions including your current browser session will be revoked."
        footer={
          <>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setConfirmLogoutAllOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              isLoading={isRevokingAll}
              onClick={() => void handleLogoutAll()}
            >
              Sign Out Everything
            </Button>
          </>
        }
      >
        <p className="text-xs text-[#C7CEDB]">
          You will be redirected to the sign-in screen and required to re-authenticate.
        </p>
      </Modal>
    </motion.div>
  );
}
